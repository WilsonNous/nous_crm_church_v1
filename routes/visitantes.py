import logging
import os
from flask import request, jsonify, Response
from flask_jwt_extended import jwt_required

from database import (
    salvar_visitante, visitante_existe, normalizar_para_recebimento,
    listar_todos_visitantes, monitorar_status_visitantes,
    visitantes_listar_fases, visitantes_listar_estatisticas,
    salvar_conversa, obter_conversa_por_visitante, get_db_connection
)
from servicos.zapi_cliente import enviar_mensagem
from servicos.fila_mensagens import adicionar_na_fila, enfileirar_boas_vindas_com_limite


def register(app):
    @app.route('/api/register', methods=['POST'])
    def register_visitante():
        data = request.get_json()
        if not data:
            return jsonify({"error": "Nenhum dado enviado."}), 400
        telefone = normalizar_para_recebimento(data.get('phone'))
        if visitante_existe(telefone):
            return jsonify({"error": "Visitante já cadastrado."}), 400
        visitante_data = {
            'nome': data.get('name'), 'telefone': telefone, 'email': data.get('email'),
            'data_nascimento': data.get('birthdate'), 'cidade': data.get('city'),
            'genero': data.get('gender'), 'estado_civil': data.get('maritalStatus'),
            'igreja_atual': data.get('currentChurch'),
            'frequenta_igreja': 1 if str(data.get('attendingChurch')).lower() == 'true' else 0,
            'indicacao': data.get('referral'), 'membro': data.get('membership'),
            'pedido_oracao': data.get('prayerRequest'), 'horario_contato': data.get('contactTime')
        }
        try:
            if salvar_visitante(**visitante_data):
                return jsonify({"message": "Cadastro realizado com sucesso!"}), 201
            return jsonify({"error": "Erro ao cadastrar visitante."}), 500
        except Exception as e:
            logging.exception(f"Erro ao salvar visitante: {e}")
            return jsonify({"error": "Erro interno do servidor"}), 500

    @app.route('/api/get-visitors', methods=['GET'])
    def api_get_visitors():
        try:
            visitantes = listar_todos_visitantes()
            visitors = []
            for v in visitantes:
                if isinstance(v, dict): visitors.append({"id": v.get("id"), "name": v.get("nome"), "phone": v.get("telefone")})
                else: visitors.append({"id": v[0], "name": v[1], "phone": v[2] if len(v) > 2 else None})
            return jsonify({"status": "success", "visitors": visitors}), 200
        except Exception as e:
            logging.error(f"Erro em /api/get-visitors: {e}")
            return jsonify({"status": "error", "message": str(e)}), 500

    @app.route('/api/monitor-status', methods=['GET'])
    def monitor_status():
        try:
            status_info = monitorar_status_visitantes()
            return jsonify(status_info), 200
        except Exception as e:
            return jsonify({"error": str(e)}), 500

    @app.route('/api/fases-visitantes', methods=['GET'])
    def get_fases_visitantes():
        try: return jsonify(visitantes_listar_fases()), 200
        except Exception as e: return jsonify({"error": str(e)}), 500

    @app.route('/api/estatisticas-visitantes', methods=['GET'])
    def get_estatisticas_visitantes():
        try: return jsonify(visitantes_listar_estatisticas()), 200
        except Exception as e: return jsonify({"error": str(e)}), 500

    @app.route('/api/send-message-manual', methods=['POST'])
    @jwt_required()
    def api_send_message_manual():
        """
        Dois fluxos explicitamente separados:
        - com visitante_id: resposta humana/pastoral, envio direto pela Z-API;
        - sem visitante_id: compatibilidade do disparo de boas-vindas em massa,
          obrigatoriamente enfileirado e sujeito ao anti-spam.
        """
        try:
            data = request.get_json() or {}
            visitante_id = data.get("visitante_id")
            numero = (data.get("numero") or data.get("telefone") or "").strip()
            mensagem = (data.get("mensagem") or data.get("message") or "").strip()
            imagem_url = data.get("imagem_url")

            if not numero:
                return jsonify({"success": False, "error": "Número não informado"}), 400
            if not mensagem:
                return jsonify({"success": False, "error": "Mensagem vazia"}), 400

            # DISPARO EM MASSA / BOAS-VINDAS: nunca usa o bypass humano direto.
            # O frontend legado não envia visitante_id. Mantemos compatibilidade,
            # mas devolvemos apenas confirmação de ENFILEIRAMENTO, não de entrega.
            if not visitante_id:
                if os.getenv('ZAPI_LICENSE_MODE', 'production').strip().lower() == 'trial':
                    return jsonify({'success': False, 'error': 'Campanhas suspensas durante a licença trial', 'code': 'licenca_trial'}), 423
                ok, motivo = enfileirar_boas_vindas_com_limite(numero, mensagem, imagem_url)
                if not ok:
                    if motivo == "duplicado":
                        return jsonify({"success": False, "error": "Boas-vindas já registrada para este telefone", "code": motivo}), 409
                    if motivo == "limite":
                        return jsonify({"success": False, "error": "Capacidade máxima de mensagens pendentes atingida", "code": motivo}), 429
                    return jsonify({"success": False, "error": "Não foi possível reservar vaga na fila", "code": motivo}), 503

                logging.info(f"📬 Boas-vindas enfileirada com anti-spam | numero={numero}")
                return jsonify({
                    "success": True,
                    "queued": True,
                    "delivery": "queued",
                    "message": "Mensagem adicionada à fila protegida."
                }), 202

            # RESPOSTA HUMANA/PASTORAL: intervenção individual no Monitor.
            telefone_db = normalizar_para_recebimento(numero)
            telefone_zapi = f"55{telefone_db}" if not str(telefone_db).startswith("55") else str(telefone_db)
            resultado = enviar_mensagem(telefone_zapi, mensagem, imagem_url=imagem_url)
            if not resultado.get("success"):
                erro = resultado.get("erro") or resultado.get("resposta") or "Z-API não confirmou o envio"
                logging.warning(f"⚠️ Resposta humana não enviada | visitante={visitante_id} | status={resultado.get('status_code')}")
                return jsonify({"success": False, "error": str(erro), "status_code": resultado.get("status_code")}), 502

            salvar_conversa(telefone_db, mensagem, "enviada", origem="humano", visitante_id=int(visitante_id))
            logging.info(f"✅ Resposta humana enviada diretamente | visitante={visitante_id} | numero={telefone_zapi}")
            return jsonify({"success": True, "message": "Mensagem enviada e confirmada pela Z-API.", "delivery": "confirmed"}), 200
        except Exception as e:
            logging.exception(f"❌ Erro em /api/send-message-manual: {e}")
            return jsonify({"success": False, "error": "Erro interno ao enviar a mensagem"}), 500

    @app.route('/api/visitantes/fase-null', methods=['GET'])
    def get_visitantes_fase_null():
        try:
            conn = get_db_connection(); cursor = conn.cursor()
            cursor.execute("SELECT v.id, v.nome, v.telefone FROM visitantes v LEFT JOIN status s ON v.id=s.visitante_id WHERE s.fase_id IS NULL OR s.fase_id='' ")
            rows = cursor.fetchall(); cursor.close(); conn.close()
            visitantes=[]
            for row in rows:
                if isinstance(row,dict): visitantes.append({"id":row.get("id"),"nome":row.get("nome"),"telefone":row.get("telefone")})
                else: visitantes.append({"id":row[0],"nome":row[1],"telefone":row[2] if len(row)>2 else None})
            return jsonify({"status":"success","visitantes":visitantes}),200
        except Exception as e:
            return jsonify({"status":"error","message":str(e)}),500

    @app.route('/api/conversas/<int:visitante_id>', methods=['GET'])
    def api_get_conversas(visitante_id):
        try:
            html=obter_conversa_por_visitante(visitante_id)
            styled_html=f'''<html><head><meta charset="utf-8"><title>Histórico de Conversas</title><style>body{{font-family:Arial,sans-serif;background:#f4f4f9;padding:20px}}.chat-conversa{{max-width:600px;margin:auto;background:#fff;border-radius:10px;padding:15px;box-shadow:0 2px 6px rgba(0,0,0,.15)}}.chat-conversa p{{padding:8px 12px;border-radius:8px;margin:8px 0}}.chat-conversa p strong{{display:block;font-size:.9em;margin-bottom:4px}}.chat-conversa p small{{display:block;font-size:.7em;color:#888;margin-top:4px}}.chat-conversa p.bot{{background:#e0f7fa;text-align:left}}.chat-conversa p.user{{background:#e8eaf6;text-align:right}}</style></head><body><h2>💬 Conversas do Visitante #{visitante_id}</h2>{html}</body></html>'''
            return Response(styled_html,mimetype='text/html')
        except Exception as e:
            return Response(f"<p>Erro: {e}</p>",mimetype='text/html',status=500)
