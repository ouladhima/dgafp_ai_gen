-- CREATE SCHEMA (choisirleservicepublic)
CREATE SCHEMA IF NOT EXISTS choisirleservicepublic;

-- CREATE TABLE in a SCHEMA (choisirleservicepublic)
CREATE TABLE IF NOT EXISTS choisirleservicepublic.assistance_candidat_email 
(
	uid INT PRIMARY KEY NOT NULL,
	message_id TEXT NOT NULL,
	in_reply_to TEXT,
	"references" TEXT,
	from_addr TEXT NOT NULL,
	to_addr TEXT NOT NULL,
	is_received_from_robot BOOLEAN,
	date TIMESTAMP WITH TIME ZONE NOT NULL,
	subject TEXT,
	text_plain TEXT,
	cleaned_text_plain TEXT,
	reference_offer TEXT,
	attachment_mail TEXT
);

-- ADD TABLE COMMENT
COMMENT ON TABLE choisirleservicepublic.assistance_candidat_email is 'Emails réçus';

-- ADD COLUMN COMMENTS
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_email.uid IS 'Le numéro d’identité unique d’un courrier éléctronique, généré par le client du serveur de messagerie.';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_email.message_id IS 'Le numéro d’identité unique d’un courrier éléctronique, généré par le serveur de messagerie.';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_email.in_reply_to IS 'Le numéro unique d’un courrier éléctronique, généré par le serveur de messagerie, auquel la réponse devrait être envoyé';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_email.references  IS 'La liste des numéros uniques des courriers éléctroniques, générés par les serveurs de messagerie, indiquant l’échange précédents';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_email.from_addr IS 'L’addresse de messagerie d’un expéditeur d’un courrier éléctronique.';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_email.to_addr IS 'L’addresse de messagerie d’un destinataire d’un courrier éléctronique.';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_email.is_received_from_robot IS 'True si un courrier éléctronique a été envoyé par le Robot Reporteur, sinon False';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_email.date IS 'La date de réception d’un courrier éléctronique';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_email.subject IS 'L’objet d’un courrier éléctronique.';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_email.text_plain IS 'Le contenu d’un courrier éléctronique (soit la partie "text/plain" d’un courrier éléctronique).';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_email.cleaned_text_plain IS 'Le contenu d’un courrier éléctronique sans les formules de politess.';

-- CREATE TABLE in a SCHEMA (choisirleservicepublic)
CREATE TABLE IF NOT EXISTS choisirleservicepublic.assistance_employer_email 
(
	uid INT PRIMARY KEY NOT NULL,
	message_id TEXT NOT NULL,
	in_reply_to TEXT,
	"references" TEXT,
	from_addr TEXT NOT NULL,
	to_addr TEXT NOT NULL,
	is_received_from_robot BOOLEAN,
	date TIMESTAMP WITH TIME ZONE NOT NULL,
	subject TEXT,
	text_plain TEXT,
	cleaned_text_plain TEXT,
	reference_offer TEXT,
	attachment_mail TEXT
);

-- ADD TABLE COMMENT
COMMENT ON TABLE choisirleservicepublic.assistance_employer_email is 'Emails réçus';

-- ADD COLUMN COMMENTS
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_email.uid IS 'Le numéro d’identité unique d’un courrier éléctronique, généré par le client du serveur de messagerie.';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_email.message_id IS 'Le numéro d’identité unique d’un courrier éléctronique, généré par le serveur de messagerie.';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_email.in_reply_to IS 'Le numéro unique d’un courrier éléctronique, généré par le serveur de messagerie, auquel la réponse devrait être envoyé';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_email.references  IS 'La liste des numéros uniques des courriers éléctroniques, générés par les serveurs de messagerie, indiquant l’échange précédents';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_email.from_addr IS 'L’addresse de messagerie d’un expéditeur d’un courrier éléctronique.';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_email.to_addr IS 'L’addresse de messagerie d’un destinataire d’un courrier éléctronique.';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_email.is_received_from_robot IS 'True si un courrier éléctronique a été envoyé par le Robot Reporteur, sinon False';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_email.date IS 'La date de réception d’un courrier éléctronique';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_email.subject IS 'L’objet d’un courrier éléctronique.';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_email.text_plain IS 'Le contenu d’un courrier éléctronique (soit la partie "text/plain" d’un courrier éléctronique).';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_email.cleaned_text_plain IS 'Le contenu d’un courrier éléctronique sans les formules de politess.';


-- CREATE TABLE in a SCHEMA (choisirleservicepublic)
CREATE TABLE IF NOT EXISTS choisirleservicepublic.assistance_candidat_response
(
	uid INT PRIMARY KEY NOT NULL,
	response TEXT,
	is_ok BOOLEAN,
	ai_process_date TIMESTAMP WITH TIME ZONE NOT NULL,
	is_reviewed_later BOOLEAN NOT NULL DEFAULT FALSE,
	send_date TIMESTAMP WITH TIME ZONE,
	delete_date TIMESTAMP WITH TIME ZONE,
	CONSTRAINT fk_email
      FOREIGN KEY(uid) 
        REFERENCES choisirleservicepublic.assistance_candidat_email(uid)
);

-- ADD TABLE COMMENT
COMMENT ON TABLE choisirleservicepublic.assistance_candidat_response is 'Les réponses aux courriers éléctroniques, générées par l’IA. Les réponses d’IA sont susceptibles d’être modifiées par les utilisateurs.';

-- ADD COLUMN COMMENTS
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_response.uid IS 'Le numéro d’identité unique d’un courrier éléctronique, auquel la réponse a été générée par l’IA';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_response.response IS 'La réponse, générée par l’IA';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_response.is_ok IS 'True, si la réponse, générée par l’IA, était évaluée comme `correcte` par l’utilisateur, sinon False. Par défault, la valeur est NULL.';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_response.ai_process_date IS 'La date de génération de la réponse d’IA.';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_response.is_reviewed_later IS 'True, si le courrier éléctronique et sa réponse d’IA ont nécessité des vérifications particulières par l’utilisateur au moins une fois, sinon False. Par default, la valeur est False.';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_response.send_date IS 'La date d’envoie de la réponse à l’éxpéditeur du courrier éléctronique.';
COMMENT ON COLUMN choisirleservicepublic.assistance_candidat_response.delete_date IS 'La date de suppression du message par l’utilisateur.';

-- CREATE TABLE in a SCHEMA (choisirleservicepublic)
CREATE TABLE IF NOT EXISTS choisirleservicepublic.assistance_employer_response
(
	uid INT PRIMARY KEY NOT NULL,
	response TEXT,
	is_ok BOOLEAN,
	ai_process_date TIMESTAMP WITH TIME ZONE NOT NULL,
	is_reviewed_later BOOLEAN NOT NULL DEFAULT FALSE,
	send_date TIMESTAMP WITH TIME ZONE,
	delete_date TIMESTAMP WITH TIME ZONE,
	CONSTRAINT fk_email
      FOREIGN KEY(uid) 
        REFERENCES choisirleservicepublic.assistance_employer_email(uid)
);

-- ADD TABLE COMMENT
COMMENT ON TABLE choisirleservicepublic.assistance_employer_response is 'Les réponses aux courriers éléctroniques, générées par l’IA. Les réponses d’IA sont susceptibles d’être modifiées par une personne physique.';

-- ADD COLUMN COMMENTS
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_response.uid IS 'Le numéro d’identité unique d’un courrier éléctronique, auquel la réponse a été générée par l’IA';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_response.response IS 'La réponse, générée par l’IA';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_response.is_ok IS 'True, si la réponse, générée par l’IA, était évaluée comme `correcte` par la personne humaine, sinon False. La valeur est NULL, si la personne humaine n’a pas laissé son évaluation.';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_response.ai_process_date IS 'La date de génération de la réponse IA.';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_response.is_reviewed_later IS 'True, si le courrier éléctronique et sa réponse d’IA ont nécessité des vérifications particulières par l’utilisateur au moins une fois, sinon False. Par default, la valeur est False.';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_response.send_date IS 'La date d’envoie de la réponse à l’éxpéditeur.';
COMMENT ON COLUMN choisirleservicepublic.assistance_employer_response.delete_date IS 'La date de suppression du message par l’utilisateur.';