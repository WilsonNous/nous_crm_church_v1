-- Somente leitura. Executar antes de qualquer recuperação supervisionada.
SELECT id, numero, status, tentativas, last_error, created_at
FROM fila_envios
WHERE id BETWEEN 11241 AND 11272
AND JSON_UNQUOTE(JSON_EXTRACT(meta_json, '$.origem')) = 'boas_vindas_massa'
ORDER BY id;

-- Conferir individualmente no provedor se houve aceitação anterior.
-- Zero tentativas não comprova ausência de entrega.
-- Não reativar registros com resultado desconhecido.
-- Não executar UPDATE em lote sem reconciliação e aprovação operacional.
-- A recuperação deve ocorrer com workers parados e IDs verificados.
