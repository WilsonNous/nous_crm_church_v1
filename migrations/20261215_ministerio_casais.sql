-- Apply to CRM database before enabling submissions. No existing records modified.
CREATE TABLE IF NOT EXISTS ministerio_casais (
 id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
 nome_1 VARCHAR(120) NOT NULL,
 nome_2 VARCHAR(120) NOT NULL,
 telefone_1 VARCHAR(20) NOT NULL,
 telefone_2 VARCHAR(20) NULL,
 nascimento_1 DATE NULL,
 nascimento_2 DATE NULL,
 casamento DATE NOT NULL,
 membro_1_id BIGINT NULL,
 membro_2_id BIGINT NULL,
 status VARCHAR(20) NOT NULL DEFAULT 'pendente',
 consentimento_em DATETIME NOT NULL,
 criado_em DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 chave_cadastro CHAR(64) NOT NULL,
 UNIQUE KEY uq_casal_cadastro (chave_cadastro),
 KEY ix_casais_status (status),
 KEY ix_casais_casamento (casamento)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
