CREATE TABLE IF NOT EXISTS ministerio_casais_eventos (
 id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
 titulo VARCHAR(120) NOT NULL,
 descricao VARCHAR(1000) NOT NULL,
 inicio DATETIME NOT NULL,
 local_evento VARCHAR(180) NOT NULL,
 capacidade INT UNSIGNED NOT NULL,
 publicado TINYINT(1) NOT NULL DEFAULT 0,
 criado_em DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 KEY ix_casais_eventos_publicados (publicado,inicio)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS ministerio_casais_inscricoes (
 id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
 evento_id BIGINT NOT NULL,
 nome_1 VARCHAR(120) NOT NULL,
 nome_2 VARCHAR(120) NOT NULL,
 telefone VARCHAR(20) NOT NULL,
 status ENUM('inscrito','confirmado','presente','cancelado') NOT NULL DEFAULT 'inscrito',
 consentimento_em DATETIME NOT NULL,
 criado_em DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE KEY uq_evento_telefone (evento_id,telefone),
 KEY ix_evento_status (evento_id,status),
 CONSTRAINT fk_casais_inscricao_evento FOREIGN KEY (evento_id) REFERENCES ministerio_casais_eventos(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
