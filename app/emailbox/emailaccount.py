import os
# from dotenv import load_dotenv

# Loading environment variables
# load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))



import logging

logger = logging.getLogger(__name__)
logger.setLevel(os.environ.get("LOGLEVEL", "ERROR"))

from datetime import date , datetime
import re
import ssl
import socket
from imapclient import IMAPClient, imapclient
from imapclient.exceptions import IMAPClientError

import smtplib
from smtplib import SMTPException

import email
from email.message import EmailMessage
from email.header import Header, make_header
from email.headerregistry import Address
from email.contentmanager import raw_data_manager

from email.parser import Parser

import mimetypes
from bs4 import BeautifulSoup

# EMAIL SERVER 
IMAP_HOST =os.environ.get("EMAIL_IMAP_HOST")
IMAP_SSL_PORT =os.environ.get("EMAIL_IMAP_SSL_PORT")

SMTP_HOST =os.environ.get("EMAIL_SMTP_HOST")
SMTP_TLS_PORT =os.environ.get("EMAIL_SMTP_TLS_PORT")


# EMAIL ACCOUNT(s):
ROBOT_REPORTER_EMAIL_ADDRESS =os.environ.get("ROBOT_REPORTER_EMAIL_ADDRESS")

CANDIDATE_EMAIL_USERNAME =os.environ.get("CANDIDATE_EMAIL_ACCOUNT")
CANDIDATE_EMAIL_PASSWORD =os.environ.get("CANDIDATE_EMAIL_PASSWORD")

EMPLOYER_EMAIL_USERNAME =os.environ.get("EMPLOYER_EMAIL_ACCOUNT")
EMPLOYER_EMAIL_PASSWORD =os.environ.get("EMPLOYER_EMAIL_PASSWORD")

# FOR EMAIL SENDING TEST(s)
RECIPIENT_EMAIL_USERNAME =os.environ.get("RECIPIENT_EMAIL_ACCOUNTS")
RECIPIENT_EMAIL_PASSWORD =os.environ.get("RECIPIENT_EMAIL_PASSWORD")


class RobotReporterEmailParser():
    """A Class to parse an email, received from a Robot Reporter.
    Args:
    - email_text (str): an email text
    """

    def __init__(self, email_text: str, raw_email: str = None):
        self.email_text = email_text
        self.raw_email = raw_email if raw_email is not None else email_text

    @property
    def firstname(self) -> str:
        """Extract the first name of a sender.
        """
        pattern = re.compile(r"(Prénom : )([\w ]+)", flags=re.IGNORECASE)
        m = pattern.search(self.email_text)
        if m:
            return m.group(2)
    
    @property
    def lastname(self) -> str:
        """Extract the last name of a sender.
        """
        pattern = re.compile(r"(Nom : )([\w ]+)", flags=re.IGNORECASE)
        m = pattern.search(self.email_text)
        if m:
            return m.group(2)
    
    @property
    def address(self) -> str:
        """Extract the email address of a sender.
        """
        pattern = re.compile(r"(Email : )([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)", flags=re.IGNORECASE)
        m = pattern.search(self.email_text)
        if m:
            return m.group(2)
    
    @property
    def text(self) -> str:
        """Extract the actual message content from the email text."""
        # Tenter d'extraire le contenu entre <pre> et </pre>
        pattern_pre = re.compile(r"<pre>(.*?)</pre>", flags=re.IGNORECASE | re.DOTALL)
        m = pattern_pre.search(self.email_text)
        if m:
            pre_text = m.group(1).strip()
            # Supprimer le préfixe "Nouveau message" s'il est présent
            prefix = "Nouveau message"
            if pre_text.lower().startswith(prefix.lower()):
                pre_text = pre_text[len(prefix):].strip()
            # Si le marqueur "Message :" est présent, récupérer le texte après sa dernière occurrence
            if "Message :" in pre_text:
                parts = pre_text.rsplit("Message :", 1)
                return parts[-1].strip()
            return pre_text
        # Repli : retourner l'email complet sans modification
        return self.email_text.strip()
    
    @property
    def reference_offer(self) -> str:
        """Extract the reference offer from a template.
        """
        pattern = re.compile(r"Référence\s*:\s*\n*([\w-]+)", flags=re.IGNORECASE)
        m = pattern.search(self.email_text)
        if m:
            return m.group(1)
    
    @property
    def attachment_mail(self) -> list:
        """Extrait l'URL des pièces jointes de l’email.
        
        Retourne:
        - list: une liste contenant les URLs extraites
        """
        urls = []
        # Recherche dans la partie HTML dans le fieldset des pièces jointes
        pattern_fieldset = re.compile(
            r'<fieldset[^>]*attachments[^>]*>.*?<a\s+href=3D"([^"]+)"',
            flags=re.IGNORECASE | re.DOTALL
        )
        for m in pattern_fieldset.finditer(self.raw_email):
            url = m.group(1)
            # Correction des coupures de ligne dans l'URL (ex: "=\r\n")
            url = url.replace("=\r\n", "").replace("=\n", "")
            urls.append(url)
        return urls



class EmailAccount():
    """A Class to retrieve/send emails by using an user account.
    
    Args:
    - username (str): the username to authenticate as
    - password (str): the password to use with username
    
    """
    imap_host = IMAP_HOST
    imap_ssl_port = IMAP_SSL_PORT
    
    smtp_host = SMTP_HOST
    smtp_tls_port = SMTP_TLS_PORT

    robot_reporter_email_address = ROBOT_REPORTER_EMAIL_ADDRESS

    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password 

    # Cache emails for AUTOREFRESH_INTERVALE (See also: imap idle session)
    # @st.cache_data(ttl=timedelta(minutes=AUTOREFRESH_MINUTES), show_spinner="Téléchargement des messages ...")

    def get_emails(self):
        """Get mails from an email account.

        Return:
        - emails (list[dict]): a list of emails
        """
        try:
            message_list = []

            with IMAPClient(host=self.imap_host, port=self.imap_ssl_port, ssl=True) as imap:
                imap.login(self.username, self.password)
                imap.select_folder("INBOX", readonly=False)
                
                logger.info("Successfully connected to an email account.")
            
                messages = imap.search([
                    u'NOT', [u'FROM', u'Mailer-Daemon@relay-smtp-out-2.ordipat.eu'],
                    u'UNSEEN'
                ])
                
                for uid, message_data in imap.fetch(messages, "RFC822").items():
                    email_message = email.message_from_bytes(message_data[b"RFC822"])
                    
                    # Extraction des headers et nettoyage
                    message_id = self.clean_header(self.email_header_decode(email_message.get("Message-ID")))
                    in_reply_to = self.clean_header(self.email_header_decode(email_message.get("In-Reply-To")))
                    references = self.clean_header(self.email_header_decode(email_message.get("References")))
                    sender = self.clean_header(self.email_header_decode(email_message.get("From")))
                    recipient = self.clean_header(self.email_header_decode(email_message.get("To")))
                    subject = self.clean_header(self.email_header_decode(email_message.get("Subject")))
                    date_str = email_message.get("Date")
                    
                    # Détermine si c'est un mail du Robot Reporter
                    is_robot = (self.robot_reporter_email_address in sender) and ('(Nouveau) Message' in subject)
                    
                    text_plain = None
                    text_html = None
                    inline_images = {}
                    
                    # Parcours unique de toutes les parties du message
                    for part in email_message.walk():
                        content_type = part.get_content_type()
                        
                        # Récupération du contenu text/plain
                        if content_type == "text/plain":
                            if text_plain is None:  # évite d'écraser le contenu si plusieurs parties existent
                                text_plain = raw_data_manager.get_content(part)
                        # Récupération du contenu HTML (uniquement pour les mails non robot Redmine)
                        elif content_type == "text/html" and not is_robot:
                            if text_html is None:
                                charset = part.get_content_charset() or 'utf-8'
                                text_html = part.get_payload(decode=True).decode(charset, errors="replace")
                    
                    # Fallback : si aucun text/plain n'est trouvé, utiliser le HTML pour les mails non robot
                    if not is_robot and text_plain is None and text_html is not None:
                        soup = BeautifulSoup(text_html, "html.parser")
                        text_plain = soup.get_text(separator="\n", strip=True)
                    
                    email_fields = {
                        "uid": uid,
                        "message_id": message_id,
                        "in_reply_to": in_reply_to,
                        "references": references,
                        "from": sender,
                        "to": recipient,
                        "date": date_str,
                        "subject": subject,
                        "is_received_from_robot": False,
                        "is_ok": None,
                        "is_sent_response": False,
                        "text_plain": text_plain,
                        "inline_images": inline_images
                    }
                    
                    # Si c'est un mail du Redmine, appliquer la logique spécifique
                    if is_robot:
                        robot_email = RobotReporterEmailParser(text_plain, email_message.as_string())
                        email_fields["is_received_from_robot"] = True
                        email_fields["from"] = f"{robot_email.lastname} {robot_email.firstname} <{robot_email.address}>"
                        email_fields["to"] = self.robot_reporter_email_address
                        email_fields["text_plain"] = robot_email.text
                        email_fields["reference_offer"] = robot_email.reference_offer
                        email_fields["attachment_mail"] = robot_email.attachment_mail
                    
                    else:
                    # Append, if an email is not from a Robot Reporter
                        attachment_parts = []
                        inline_parts = []
                        for part in email_message.walk():
                            # Ignorer les conteneurs multipart
                            if part.get_content_maintype() == "multipart":
                                continue

                            disposition = (part.get("Content-Disposition") or "").lower()

                            # Identifier une image inline : Content-ID présent, type image et disposition inline ou vide
                            if part.get("Content-ID") and part.get_content_type().startswith("image/") and "inline" in disposition:
                                inline_parts.append(part)
                            # Sinon, considérer la partie comme pièce jointe si un filename existe ou si 'attachment' est présent dans la disposition
                            elif part.get_filename() or "attachment" in disposition:
                                attachment_parts.append(part)

                        urls = []
                        # Cas 3 : les deux types sont présents
                        if attachment_parts and inline_parts:
                            # Génération des URLs pour les pièces jointes : part=2, part=3, ...
                            counter_att = 2
                            for part in attachment_parts:
                                url = f"https://choisirleservicepublic.ordipat.eu/service/home/~/?auth=co&loc=fr_FR&id={uid}&part={counter_att} "
                                urls.append(url)
                                counter_att += 1

                            # Génération des URLs pour les images inline : part=1.2, part=1.3, ...
                            counter_inline = 2
                            for part in inline_parts:
                                url = f"https://choisirleservicepublic.ordipat.eu/service/home/~/?auth=co&loc=fr_FR&id={uid}&part=1.{counter_inline} "
                                urls.append(url)
                                counter_inline += 1
                        else:
                            # Cas 1 ou 2 : uniquement pièces jointes ou uniquement images inline
                            counter = 2
                            for part in attachment_parts + inline_parts:
                                url = f"https://choisirleservicepublic.ordipat.eu/service/home/~/?auth=co&loc=fr_FR&id={uid}&part={counter} "
                                urls.append(url)
                                counter += 1

                        email_fields["attachment_mail"] = urls

                    
                    email_fields["cleaned_text_plain"] = self.clean_text(email_fields.get("text_plain"))
                    
                    message_list.append(email_fields)
                    imap.add_flags(uid, [imapclient.SEEN])
            
            return message_list
        except (IMAPClientError, socket.gaierror) as e:
            logger.error("Could not connect to IMAP server and load emails. More details: %s" % e)
            return []
    
    def _send_email(self, msg: EmailMessage): # to_addrs: list[str], subject: str, content: str
        """Send an email with a user account to the list of address.
        """
        try:
            with smtplib.SMTP(self.smtp_host, port=self.smtp_tls_port) as smtp:
                context = ssl.create_default_context()
                smtp.starttls(context=context) # smtp.starttls()
                smtp.login(self.username, self.password)

                smtp.send_message(msg)
        except (SMTPException, socket.gaierror) as e:
            logger.error("SMTP: could not send an email. More details: %s" %e)
        
    
    def _append_to_folder(self, folder: str, uid: int, message: EmailMessage = None):
        """Append an email (msg) to a folder.
        Args:
        - folder (str) : a detination folder
        - uid (int): the unique Id of an email
        - message (EmailMessage): an email message
        """

        # Set up Email flags (depend on a destination folder <- !!! IMPORTANT!!!) 
        flags = {
            "SENT": [imapclient.SEEN, imapclient.ANSWERED],
            "Trash": [imapclient.SEEN]
        }
        
        try:
            # Check if 'uid' is not NULL
            if not isinstance(uid, int):
                # uid = uid.item() # convert 'numpy.int64' --> 'int'
                uid = int(uid)


            with IMAPClient(host=self.imap_host, port=self.imap_ssl_port, ssl=True) as imap:
                imap.login(self.username, self.password)
                imap.select_folder('INBOX', readonly=False)

                if message is None:
                    # Try to retrieve 'message' from INBOX folder 
                    message_data = imap.fetch([uid], "RFC822").get(uid)

                    if message_data:
                        message = email.message_from_bytes(message_data[b"RFC822"])

                if message:
                    # Append an email into a destination folder and set up specific email flags
                    imap.select_folder(folder, readonly=False)
                    imap.append(folder, message.as_string(), flags=flags[folder])
                    # imap.unselect_folder()

                    # Delete an email from 'INBOX' folder
                    imap.select_folder('INBOX', readonly=False)
                    imap.delete_messages(uid)

        except (ValueError) as e:
            logger.error("Could not convert an email uid to the type 'Integer'. More details: %s" %e)
        except KeyError as e:
            logger.error("Could not find email flags settings for a destination folder `%s`. More details: %s" %(folder, e)) 
        except (IMAPClientError, socket.gaierror) as e:
            logger.error("IMAP server: %s" %e)


    def reply(self, uid: int, message_id: str, in_reply_to: str, references: str, to_addrs: list[str], subject: str, content: str, attachments: list = None):
        """
        """
        # ########################## #
        #  Prepare an Email Message  #
        # ########################## #
        msg = EmailMessage()
        msg['Message-ID'] = email.utils.make_msgid()
        msg['Date'] = email.utils.formatdate()
        msg['From'] = Address(addr_spec=self.username)
        msg['Subject'] = subject
        msg.set_content(content)

        # msg['To'] = [Address(addr_spec=address) for address in to_addrs]

        # Parse an email adresse from string
        tmp_msg = email.message_from_string(
            f"To: {','.join(to_addrs)}\n"
        )

        msg['To'] = tmp_msg['To']
        
        if in_reply_to:
            msg['In-Reply-To'] =  in_reply_to[1:-1] # !!! IMPORTANT !!!: we set a relation with an email we are replying to !!!!
        else:
            # Extract 'message_id' from the template <message_id> (without <>)
            msg['In-Reply-To'] = message_id[1:-1]

        if references:
            msg['References'] = Header(references).append(msg['Message-ID'])
        else:
            msg['References'] = Header(msg['Message-ID']).encode() # !!! IMPORTANT !!!: we set an initial references with an email we are replying to !!!!

        
        if attachments:
            for attachment in attachments:
                # attachment est un objet de type UploadedFile (par exemple) provenant de Streamlit
                file_data = attachment.read()  # lecture du contenu binaire
                filename = attachment.name
                ctype, encoding = mimetypes.guess_type(filename)
                if ctype is None or encoding is not None:
                    ctype = "application/octet-stream"
                maintype, subtype = ctype.split('/', 1)
                msg.add_attachment(file_data, maintype=maintype, subtype=subtype, filename=filename)

        # #################### #
        #  Send a Reply Email  #
        # #################### #
        self._send_email(msg)

        # ######################################## #
        #  Append a Reply Email to a folder 'SENT' #
        # ######################################## #
        self._append_to_folder('SENT', uid, message=msg)
    
    def delete(self, uid: int):
        """Delete an email, based on its uid. 

        Args:
        - uid (int): the unique ID of an email

        """
        self._append_to_folder('Trash', uid, message=None)       
    

    def email_header_decode(self, header_value):
        """Decode an email header value. 
        """
        # Check if header_value is not NULL
        # if header_value:
        #    for header, encoding in email.header.decode_header(header_value):
        #        if encoding:
        #            return header.decode(encoding)
        #        else:
        #            return header
        if header_value:
            decoded_headers = [header.decode(encoding) if (encoding and encoding != "unknown-8bit") else header for header, encoding in email.header.decode_header(header_value)]
    
            return ''.join(header.decode() if type(header)==bytes else header for header in decoded_headers)
    

    def clean_header(self, header_value: str)-> str:
        """Remove '\n\r\t' from a header value."""
        if header_value:
            return re.sub(r'\s+', " ", header_value)


    def clean_text(self, text:str)-> str:
        """Remove the greetings and closings phrases from an email text.
        
        Args:
        - text (str): an email text

        Return:
        - cleaned_text (str)
        """
        # RegEx to catch the email greetings
        email_greetings = "|".join(["Bonjour", "Bonsoir", 
                                    "Hello", "^\s*Hi", "^\s*Hol(a|à)", "Salut", 
                                    "Madame,\s*Monsieur", "^\s*Monsieur\s+le\s+Directeur",
                                    "^\s*Madame", "^\s*Monsieur"])
        
        # RegEx to catch the email closing phrases (with '\s' added)
        email_closing_phrases = "|".join([
                                        # "Merci" + re.escape(".") + "?$",
                                        # "Merci\s+(beaucoup|à\s+vous)",
                                        "Merci\s+(d['’]|par)?\s+avance",
                                        "Merci\s+de\s+votre\s+retour",
                                        "(Par\s+avance\s+)?je\s+vous\s+(en)?\s+remercie\s+(de\s+biens\s+vouloir)?", 
                                        "Je\s+vous\s+(en)?\s*remercie\s+(d['’]|par)\s+avance",
                                        "En\s+vous\s+remerciant\s+(par\s+avance|pour\s+votre\s+retour|pour\s+votre\s+aide\s+)?",
                                        "Nous\s+vous\s+en\s+remercions",
                                        "Je\s+(reste|me\s+tiens)\s+à\s+votre\s+disposition",
                                        "Dans\s+l['’]attente\s+de\s+votre\s+réponse",
                                        "Vous\s+en\s+souhaitant\s+bonne\s+réception",
                                        "Bon\s+après\s*-\s*midi",
                                        "Bonne\s+fin\s+d['’]année", 
                                        "(Merci\s+et)?\s+Bonne\s+journée",
                                        "Très\s+belle\s+journée",
                                        "Cordialement", "CDT", "Cord", "(Bien)?\s*cdlt",
                                        "Bien\s+cordialement", 
                                        "Bien\s+à\s+[toi|vous]",
                                        re.escape("A+"),
                                        "---Fichiers---",
                                        "De\s+:",
        ])
        
        if text:
            # Search the email greetings
            pattern = re.compile(rf"({email_greetings},*\s*)", flags=re.IGNORECASE|re.DOTALL)
            m = pattern.search(text)
            if m:
                text = text[m.end():] # extract the text after
                
                # Search any character which is not a word character (at the beginning)
                m = re.search("[\W]*", text)
                if m:
                    text = text[m.end():] # extract the text after

            # Search the email closings phrases
            pattern = re.compile(rf"({email_closing_phrases})", flags=re.IGNORECASE|re.DOTALL)
            m = pattern.search(text)
            if m:
                text = text[:m.start()] # extract the text before

                # Search any character which is not a word character (at the end)
                m = re.search("[\W]*$", text, flags=re.DOTALL)
                if m:
                    text = text[:m.start()] # extract the text before
            
            return text
    

    
    ######################
    ## FOR TESTS ONLY   ##
    ######################
    def get_email_by_uid(self, uid: int):
        """Retrieve a specific email based on its UID.

        Args:
        - uid (int): the unique ID of an email

        Returns:
        - email_fields (dict): the fields of the email (from, subject, body, etc.)
        """
        try:
            with IMAPClient(host=self.imap_host, port=self.imap_ssl_port, ssl=True) as imap:
                imap.login(self.username, self.password)
                imap.select_folder("INBOX", readonly=True)  # Ouvre la boîte de réception en mode lecture seule

                # Récupérer le message en utilisant son UID
                message_data = imap.fetch([uid], "RFC822").get(uid)

                if message_data:
                    email_message = email.message_from_bytes(message_data[b"RFC822"])

                    # Extraction du contenu textuel
                    text_content = None
                    text_html = None
                    for part in email_message.walk():
                        content_type = part.get_content_type()
                        if content_type == "text/plain":
                            text_content = part.get_payload(decode=True).decode(part.get_content_charset(), errors="replace")
                        elif content_type == "text/html":
                            text_html = part.get_payload(decode=True).decode(part.get_content_charset(), errors="replace")
                    # Fallback : utiliser le HTML si aucun text/plain n'est trouvé
                    if text_content is None and text_html is not None:
                        soup = BeautifulSoup(text_html, "html.parser")
                        text_content = soup.get_text(separator="\n", strip=True)

                    # Extraction et nettoyage des headers
                    email_fields = {
                        "uid": uid,
                        "message_id": self.clean_header(self.email_header_decode(email_message.get("Message-ID"))),
                        "from": self.clean_header(self.email_header_decode(email_message.get("From"))),
                        "to": self.clean_header(self.email_header_decode(email_message.get("To"))),
                        "date": email_message.get("Date"),
                        "subject": self.clean_header(self.email_header_decode(email_message.get("Subject"))),
                        "text_plain": text_content,
                    }

                    # Récupération des pièces jointes et images inline
                    attachment_mail = []
                    part_index = 1
                    for part in email_message.walk():
                        disposition = (part.get("Content-Disposition") or "").lower()
                        # On considère comme "pièce jointe" si le part a un filename ou si la disposition contient "attachment"
                        # ou si c'est une image inline identifiée par un Content-ID.
                        if part.get_filename() or "attachment" in disposition or ((disposition in ("", "inline")) and part.get("Content-ID")):
                            part_index += 1
                            url_pj = f"https://choisirleservicepublic.ordipat.eu/service/home/~/?auth=co&loc=fr_FR&id={uid}&part={part_index}"
                            attachment_mail.append(url_pj)
                    email_fields["attachment_mail"] = attachment_mail

                    return email_fields
                else:
                    raise ValueError(f"Email with UID {uid} not found.")
        except (IMAPClientError, socket.gaierror) as e:
            logger.error(f"Could not retrieve email with UID {uid}. More details: {e}")
            return None

    
if __name__ == "__main__":
    # ################################ #
    #       Email Account Test         #          
    # ################################ #
    # email_account = EmailAccount(CANDIDATE_EMAIL_USERNAME, CANDIDATE_EMAIL_PASSWORD)
    # email_account = EmailAccount(EMPLOYER_EMAIL_USERNAME, EMPLOYER_EMAIL_PASSWORD)
    print(IMAP_SSL_PORT)
    # uid = 46083  
    # email_fields = email_account.get_email_by_uid(uid)
    # print(email_fields)

    # emails = email_account.get_emails()
    # print(emails)






 