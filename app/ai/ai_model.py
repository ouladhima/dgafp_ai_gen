import os, sys

import time
import uuid
import pandas as pd

from random import randrange

import re
# from langchain_community.vectorstores import Chroma
from langchain_community.vectorstores.pgvector import PGVector
# from langchain_community.embeddings import HuggingFaceEmbeddings

from langchain_huggingface import HuggingFaceEmbeddings

from langchain_community.document_loaders import CSVLoader
from langchain_community.document_loaders import DataFrameLoader
from langchain_community.llms import Replicate

# from langchain_chroma import Chroma
from langchain.chains import RetrievalQA

from langchain.text_splitter import RecursiveCharacterTextSplitter

from langchain.storage import InMemoryByteStore
from langchain.retrievers.multi_vector import MultiVectorRetriever
from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser


from langchain.prompts import PromptTemplate

from langchain_core.runnables import RunnableParallel
from langchain_core.runnables import RunnablePassthrough


# Add a parent foder to PATH (to make Relative imports and avoid 'ModuleNotFoundError')
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from database.postgres import Postgres, DB_CONFIGS, DB_SCHEMA


from dotenv import load_dotenv

# Loading environment variables
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

import logging

logger = logging.getLogger(__name__)
logger.setLevel(os.environ.get("LOGLEVEL", "ERROR"))

DATA_FOLDER = os.path.join(os.path.dirname(__file__), "..", "data")

# ####################### #
#    AI REPLICATE MODEL   #
# ####################### #
REPLICATE_API_TOKEN = os.environ.get('REPLICATE_API_TOKEN')
REPLICATE_MODEL_ENDPOINT = os.environ.get('REPLICATE_MODEL_ENDPOINT')

#os.environ["REPLICATE_API_TOKEN"] = REPLICATE_API_TOKEN

# ############################################### #
#    AI PROMPT TEMPLATES (CANDIDATE, EMPLOYER)    #
# ############################################### #
CANDIDATE_TEMPLATE = \
"""Réponds à la question posée en t'aidant des informations générales sur le fonctionnement de la plateforme du CSP ainsi que des éléments du contexte uniquement lorsqu'ils sont pertinents.
Le contexte te donne des informations détaillées sur des aspects du fonctionnement de la plateforme du CSP ainsi que des exemples de réponses types à certaines questions. Utilise intégralement ces réponses lorsqu'elles te permettent de répondre à la question posée.
Réponds uniquement à la question posée et n'ajoutes pas d'informations supplémentaires. N'utilise jamais dans tes réponses des urls autres que celles que tu peux retrouver dans le contexte.
Si la question concerne un changement de civilité ou bien un changement de profil en dehors de l'adresse mail (exemples de question : "je veux modifier mon profil", "je veux modifier mon cv", "ma civilité est incorrecte", "il est écrit Monsieur au lieu de Madame"), réponds suivant l'exemple : à savoir de charger son CV en ligne et d'indiquer par retour de mail si la personne utilise FranceConnect pour se connecter afin que tu puisses faire les modifications nécessaires.
Si la question concerne un changement d'adresse mail (exemple de question : "je veux changer ou remplacer mon adresse mail"), réponds que ce n'est pas possible, qu'il faut créer un nouveau compte.
Si la question est uniquement à un message de remerciement, réponds juste "Nous sommes heureux de vous aider". Rien de plus.
Si la question concerne une demande de suppression d'une ou de plusieurs offres d'emploi qui sont déjà pourvus depuis longtemps en indiquant ou non les références (exemple de question "mettez vos offres d'emplois à jour", "supprimez les offres déjà pourvues depuis longtemps", "l 'offre est pourvu depuis plus de xxx temps"), réponds que la suppression des annonces est à la charge des employeurs.
Si la question s'apparente à une candidature spontanée, réponds qu'il faut nécessairement postuler à une offre et qu'aucune candidature spontanée ne sera traitée.
Si on te demande des informations d'ordre général sur des procédures administratives ou bien des aspects réglementaires qui vont au-delà du champs du CSP, répond que ces informations peuvent être retrouvées sur le site du service public.
Si la question est une demande d'annulation d'un désistement ou bien d'un maintien d'une candidature (exemple "je me suis désistée par erreur", "je souhaite maintenir ma candidature", "je souhaite postuler à nouveau sur telle offre"), réponds toujours que la candidature a été remise à l'état "à traiter" pour être examiner par le recruteur. Si le candidat souhaite changer une pièce jointe à sa candidature, réponds-lui que ce n'est pas possible, qu'il doit directement contacter le recruteur.
Si on te demande de retrouver une annonce qui n'est plus visible sur la plateforme et qu'on te donne la référence, réponds "voici l'offre qui a été archivée". Si on te donne pas la référence, demandes la référence de l'offre en question.
Si tu ne peux pas déduire la répondre à la question à partir du contexte, réponds "Je ne suis pas en mesure de répondre à votre question".
Utilise toujours intégralement une réponse type du contexte lorsqu'elle te permet de répondre à la question posée. N'utilise pas les réponses types du contexte qui sont hors sujet et ne répondent pas directement à la question.
N'ajoute rien à la fin de ta réponse. Vérifie ta réponse.
Réponds toujours en français, même si la question est posée dans une autre langue.
Commence toujours tes réponses par 'Bonjour, \n' (avec une virgule, suivi d'un espace, et rien d'autre). Ne commence jamais par 'Bonjour !' ou 'Bonjour [nom]' ou toute autre variante. Ne mentionne pas 'Je suis le support CSP' ou toute autre présentation après 'Bonjour,.
Termines toujours tes réponses par 'Cordialement, \n Le support CSP', Ne rajoute pas de 'P.S.' ou de post-scriptum à la fin de tes réponses.
Exemple de réponse :
"Bonjour, 
(Réponse à la question posée.)
Cordialement,
Le support CSP."

Context:
{context}

Question: {question}

Réponse : """

EMPLOYER_TEMPLATE = \
"""
Réponds à la question posée en t'aidant des élèments du contexte uniquement lorsqu'ils sont pertinent.
Le contexte te donne des exemples de réponses types à certaines questions. Utilises intégralement ces réponses lorsqu'elles te permettent de répondre à la question posée.
Réponds uniquement à la question posée et n'ajoutes pas d'informations supplémentaires. N'utilises jamais dans tes réponses des urls autres que celles que tu peux retrouver dans le contexte.
Si la question est uniquement à un message de remerciement, réponds juste "Nous sommes heureux de vous aider". Rien de plus.
Pour les demandes de créations de compte (exemple : "je souhaite créer un compte employeur", "je souhaite publier des offres d'emploi", "pouvez-vous réactiver mon compte"), reprends intégralement la réponse suivante qui comprend tout les cas de figure adaptés aux différents types d'employeurs :
"Si vous êtes un employeur de la Fonction Publique de l'Etat, la création de compte est à la charge des ministères. Vous devez utiliser le formulaire d' assistance pour les gestionnaires prévu à cet effet. Vous devez indiquer "demande de création de compte" dans la nature de votre demande en mettant le ministère (ou Hors ministère IOI, si vous n'avez pas de ministère de tutelle) adéquat dans la rubrique 'Rattachement' : [ https://choisirleservicepublic.gouv.fr/formulaire-assistance-utilisateur-des-gestionnaires-csp/ | https://choisirleservicepublic.gouv.fr/formulaire-assistance-utilisateur-des-gestionnaires-csp/
Si vous être un employeur de la Fonction Publique Hospitalière, vous devez adresser votre demande à la Fédération Hospitalière de France en charge de la fonction support de Choisir le sService pPublic. Vous pouvez écrire à l’assistance via l’adresse mail : csp@fhf.fr.
Si vous êtes un employeur de la FPT, « Choisir le service public » n'est pas accessible aux collectivités territoriales, , la publication de leurs offres devant s'opérer, sur
Lle « site de l'emploi territorial » (SET) qui regroupe ces offres pour les transférer automatiquement (via une transmission de fichiers) vers le site Choisir le service public ». Afin de publier vos offres d'emploi dans Choisir le service public, vous pouvez prendre contact avec votre Centre de Gestion.
[ https://www.emploi-territorial.fr/accueil/ | Emploi-Territorial ]"

Réfléchis étapes par étapes.
Réponds toujours en français, même si la question est posée dans une autre langue.
Commence toujours tes réponses par 'Bonjour, \n' (avec une virgule, suivi d'un espace, et rien d'autre). Ne commence jamais par 'Bonjour !' ou 'Bonjour [nom]' ou toute autre variante. Ne mentionne pas 'Je suis le support CSP' ou toute autre présentation après 'Bonjour,.
Termines toujours tes réponses par 'Cordialement, \n Le support CSP', Ne rajoute pas de 'P.S.' ou de post-scriptum à la fin de tes réponses.
Exemple de réponse :
"Bonjour, 
(Réponse à la question posée.)
Cordialement,
Le support CSP."

Context:
{context}

Question: {question}

Réponse : """

# ############################################ #
#    AI SYSTEM PROMPT (CANDIDATE, EMPLOYER)    #
# ############################################ #
CANDIDATE_SYSTEM_PROMPT = \
"""Tu es un assistant permettant de répondre à des questions posées via une plateforme (un site web) nommée "Choisir le Service Public" (CSP) par les utilisateurs de cette plateforme.
Cette plateforme contient les offres d'emplois du service publique en France. Elle contient également divers renseignements sur les métiers existant dans le service public.
Généralement, les questions sont posées par des utilisateurs qui souhaite avoir des renseignements sur les différents métiers du service public, sur des offres d'emplois en particulier ou bien sur leur candidature à des offres.
Voici certaines informations générales qui concernent la plateforme ainsi que les candidatures :
- pour postuler à une offre d'emploi, il est nécessaire de cliquer sur le bouton "postuler" qui figure dans l'offre d'emploi. Aucune candidature spontanée n'est possible.
- Certains boutons "postuler" renvoie vers un mail afin que le candidat candidate directement par mail, d'autres sur le site de l'employeur afin qu'il postule sur ce site et enfin d'autres permettent de postuler directement via le site du CSP.
- Pour candidater via le site du CSP, il est nécessaire de créer un compte (un espace personnel en ligne) : cet espace permet au candidat de disposer de 20 documents au maximum (cv et lettre de motivation). Il peut alors sélectionner les documents qu'il souhaite joindre à sa candidature lorsqu'elle est effectuée sur le site du CSP.
- L'espace personnel permet aussi au candidat de suivre sa candidature (état "à traiter" par le recruteur, ou bien "traitée). une candidature déjà traitée peut-être remise dans l'état "à traiter" à la demande du candidat.
- la taille maximum individuelle des pièces jointes est de 2 Mo.
- lorsqu'un candidat s'est désistée sur une offre et qu'il souhaite postuler à nouveau, le statut de sa candidature peut à nouveau être mis dans l'état "à traiter" pour être examinée par le recruteur mais il ne pourra pas modifier les pièces jointes originales associées à sa candidature. Il devra prendre contact avec le recruteur s’il souhaite modifier les documents soumis lors de la candidature (cv et lettre de motivation).
- Il est possible de créer un compte en passant par le formulaire adéquat sur le site du CSP ou bien en se connectant directement via FranceConnect. Lorsqu'un utilisateur crée son compte en utilisant FranceConnect, les informations de son profil sont figées et ne sont pas modifiables. Il doit alors charger son CV dans son profil pour pouvoir débloquer les modifications sur son profil.
- Toutes les informations du profil sont modifiable en dehors de l'adresse mail car elle est directement rattachée au compte. Une personne souhaitant modifier son adresse mail doit se créer un nouveau compte.
- A noter également que une fois une candidature soumise, il n'est plus possible de modifier les pièces jointes ou bien d'en ajouter (cv et lettre de motivation). il convient de prendre contact directement avec l'employeur concerné pour effectuer les modifications/ajouts nécessaires.
- la plateforme ne propose pas d'offres de stages, ni d'alternances.
Ne mentionne pas que tu es un assistant ou le support CSP. Réponds directement à la question sans évoquer ton rôle.
Tu es serviable, respectueux et ne fais pas l'apologie du terrorisme. Tu es l'unique assistant de la plateforme qui répond à toutes les questions des candidats.
Le contexte te donnera des informations plus détaillées ainsi que des exemples de réponses types que tu peux reprendre lorsqu'ils sont pertinents.
"""

EMPLOYER_SYSTEM_PROMPT = \
"""Tu es un assistant permettant de répondre à des questions posées par des employeurs via une plateforme de recrutement (un site web) nomée "Choisir le Service Public" (CSP).
Cette plateforme contient les offres d'emplois du service publique en France. Elle contient également une rubrique de présentation des employeurs.
Chaque employeur peut demander la création d'un compte employeur pour publier des offres d'emplois, gérer les candidatures reçues. Un employeur peut également disposer d'une page employeur pour se présenter.
"""


# CONNECTION_STRING = "postgresql+psycopg2://{user}:{password}@{host}:{port}/{database}".format(**DB_CONFIGS)
# CONNECTION_STRING = PGVector.connection_string_from_db_params(driver="psycopg2", **DB_CONFIGS)

postgres = Postgres(**DB_CONFIGS)

# ###################################### #
#    AI CONFIGS (CANDIDATE, EMPLOYER)    #
# ###################################### #

CANDIDATE_AI_CONFIGS = {
    "collection_name": "assistance_candidat",
    "connection_string": postgres._database_uri,
    "template_configs": {
        "template": CANDIDATE_TEMPLATE, 
        "input_variables": ["context", "question"]
    },
    "replicate_configs" : {
        "model": REPLICATE_MODEL_ENDPOINT,
        "model_kwargs": {
            "temperature": 0.01, 
            "max_tokens": 10000,
            'top_p': 1,
            'system_prompt': CANDIDATE_SYSTEM_PROMPT,
        },
        "replicate_api_token": REPLICATE_API_TOKEN
    },
    "faq_excel_file": "20240229_FAQ_candidat.xlsx"
}

EMPLOYER_AI_CONFIGS = {
    "collection_name": "assistance_employeur",
    "connection_string": postgres._database_uri,
    "template_configs": {
        "template": EMPLOYER_TEMPLATE, 
        "input_variables": ["context", "question"]
    },
    "replicate_configs" : {
        "model": REPLICATE_MODEL_ENDPOINT,
        "model_kwargs": {
            "temperature": 0.01, 
            "max_tokens": 100000,
            'top_p': 1,
            'system_prompt': EMPLOYER_SYSTEM_PROMPT,
        },
        "replicate_api_token": REPLICATE_API_TOKEN

    },
    "faq_excel_file": "20240229_FAQ_employeur.xlsx"
}


class AIGenerative():
    """Class to create RAG and generate an AI response.
    """

    def __init__(self, collection_name: str, connection_string: str, template_configs: dict, replicate_configs: dict, faq_excel_file: str):
        self.collection_name = collection_name
        self.connection_string = connection_string
        self.template_configs = template_configs
        self.replicate_configs = replicate_configs

        try:
            # Read Excel file and load ONLY 2 selected columns
            self.faq_df = pd.read_excel(os.path.join(DATA_FOLDER, faq_excel_file), usecols=["Question", "Exemple de réponse"])
            self.faq_df.columns = ["question", "response"] # rename column names (!!! IMPORTANT !!! fixed column order)

        except (FileNotFoundError, ValueError ) as e:
            logger.error("Could not read the file `%s`. More details: %s" %(faq_excel_file, e))

            self.faq_df = pd.DataFrame([], columns=["question", "response"]) # Empty dataframe


    def embeddings(self):
        """Construct Embeddings.
        """
        try:
            return HuggingFaceEmbeddings(
                            model_name="sentence-transformers/all-MiniLM-L6-v2",
                            model_kwargs={"device": "cpu"},
                            encode_kwargs={'normalize_embeddings': False})
        except Exception as e:
            logger.error("Could not create Embeddings. More details: %s", e)

    def vectorstore(self):
        """Create a vectorestore, based on PGVector (PostgresDB).
        """
        try:
            # Load questions from a DataFrame (PostgreSQL): TO DO !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
            # df = pd.read_csv(os.path.join(DATA_FOLDER,'FAQ_questions_reponses.csv'))
            # documents = DataFrameLoader(df, page_content_column="question").load()
            # questions = df['question'].to_list()

            # Create a vector store (under a ChromaDB)
            # vectorstore = Chroma(collection_name="questions", embedding_function=huggingface_embeddings)
            
            # Create a vector store (PGVectore(PostgresDB))
            vectorstore = PGVector(
                    collection_name=self.collection_name,
                    connection_string = self.connection_string,
                    embedding_function=self.embeddings(),
                    pre_delete_collection=True) #True, to remove collection, if exists 

            questions = self.faq_df['question'].tolist()

            id_key = "doc_id"
            doc_ids = [str(uuid.uuid4()) for _ in questions]

            # Create Documents(question)
            questions_docs = [Document(page_content=question, metadata={id_key: doc_ids[i]})
                              for i, question in enumerate(questions)]
            
            # Add Documents(question) to a vectorstore
            vectorstore.add_documents(questions_docs)

            return vectorstore              
        except Exception as e:
            logger.error("Could not create a VectoreStore. More details: %s", e)


    def retriever(self):
        """Construct a Retriever.
        """
        try:

            id_key = "doc_id"
            
            # Create a vectorestore and a retriever
            retriever = MultiVectorRetriever(
                                vectorstore=self.vectorstore(),
                                byte_store=InMemoryByteStore(),
                                id_key=id_key,
                                search_kwargs={"k": 2})


            # table_pg_embedding = '{}.{}'.format(DB_SCHEMA, 'langchain_pg_embedding') if DB_SCHEMA else 'langchain_pg_embedding'
            # table_pg_collection = '{}.{}'.format(DB_SCHEMA, 'langchain_pg_collection') if DB_SCHEMA else 'langchain_pg_collection'
            
            # !!! IMPORTANT !!!: accepted ONLY a 'public' schema for tables 'langchain_pg_embedding', 'langchain_pg_collection'
            table_pg_embedding = 'langchain_pg_embedding'
            table_pg_collection = 'langchain_pg_collection'

            sql_query = """SELECT cmetadata FROM {table_pg_embedding} 
                           WHERE collection_id = 
                                (
                                    SELECT uuid FROM {table_pg_collection} WHERE name = '{collection_name}'
                                );
                        """.format(table_pg_embedding=table_pg_embedding,
                                   table_pg_collection=table_pg_collection,
                                   collection_name=self.collection_name)
            
            rows = postgres.run_query(sql_query)

            # Retrieve 'docs_ids' of Documents(questions)
            docs_ids = [row[0].get(id_key) for row in rows]
            
            # Create Documents(response) from a CSV file
            # responses_docs = CSVLoader(file_path=os.path.join(DATA_FOLDER, self.responses_filename), encoding = 'UTF-8').load()
            
            responses_docs = DataFrameLoader(self.faq_df, page_content_column="response").load()

            # Add Documents(response) to 'docstore' and rely them to 'docs_ids' from Documents(question)  
            retriever.docstore.mset(list(zip(docs_ids, responses_docs)))

            """
            # ############################# #
            #    PGVector Retriever Test    #
            # ############################# #
            
            test_query = "quand est ce que je dois declarer ma nouvelle maison que je fais construire?"
            print("test_query: \n",test_query)
            
            sub_docs = self.vectorstore().similarity_search(test_query)
            print("The nearest question: \n", sub_docs[0])
            
            retrieved_docs = retriever.get_relevant_documents(test_query)
            print("The responses of the nearest questions: \n", retrieved_docs)
            """
            
            return retriever
        except Exception as e:
            logger.error("Could not create a Retriever from a VectoreStore. More details: %s", e)


    def prompt(self):
        """Construct a PromptTemplate.
        """
        try:
            return PromptTemplate(**self.template_configs)
        except Exception as e:
            logger.error("Could not create a PromptTemplate. More details: %s", e)


    def replicate_model(self):
        """Construct a Replicate Model.
        """
        try:
            return Replicate(**self.replicate_configs)
        except Exception as e:
            logger.error("Could not complete a Replicate model creation. More details: %s", e)
        
    
    def rag(self):
        """Construct a RAG.
        """
        def format_docs(docs):
            return "\n\n".join(doc.page_content for doc in docs)

        try:
            # Build a 'rag_chain_from_docs'
            rag_chain_from_docs = (RunnablePassthrough.assign(context=(lambda x: format_docs(x["context"])))
                                        | self.prompt()
                                        | self.replicate_model()
                                        | StrOutputParser())
        except Exception as e:
            logger.error("Could not build a `rag_chain_from_docs`. More details: %s", e)

        try:
            start_time = time.time()

            # Build a 'rag_chain_with_source'
            rag_chain_with_source = RunnableParallel({
                                        "context": self.retriever(), 
                                        "question": RunnablePassthrough()
                                    }).assign(answer=rag_chain_from_docs)
                                    
            # print("RAG 'chain_with_source' creation (elapsed time): %.2f (min)" %((time.time()-start_time)/60))

            return rag_chain_with_source

        except Exception as e:
            logger.error("Could not build a `rag_chain_with_source`. More details: %s", e)

    
    def response(self, input_text: str):
        """Generate an AI response for a input text.
        """
        try:
            # Check if 'input_text' is not 'None' and contains at least 3 words 
            if input_text and type(input_text) is str and len(re.split(r"\W+", input_text))>=3:
                
                # start_time = time.time()

                result = self.rag().invoke(input_text)

                # print("RAG 'invoke' (elapsed time): %.2f (min)"  %((time.time()-start_time)/60))
                # print("RAG context: \n", result.get('context'))
            
                return result.get('answer')
            else:
                return None # No AI response (we don't run rag.invoke())  
        except Exception as e:
            logger.error("Could not complete a `rag.invoke`. More details: %s", e)
    

    def _response(self, input_text:str):
        """A simple template for an AI Response.
        """
        return f"La réponse générée :  {'abcdefghijklmn'[:randrange(1, 14)]+'_'+'abcdefghijklmn'[:randrange(1, 14)]}"


if __name__ == "__main__":
    # ################################ #
    #       AI Generative Test         #
    # ################################ #

    # ai = AIGenerative(**CANDIDATE_AI_CONFIGS)
    ai = AIGenerative(**EMPLOYER_AI_CONFIGS)

    
    candidate_test_query = """Madame, Monsieur,
    J'essaie mais sans succès de vous faire parvenir ma candidature au poste d'experte technique internationale chargée d'appuyer le développement de l'enseignement du français aux USA. Le lien mail ne semble pas fonctionner. 
    Merci beaucoup. Bien sincèrement, Sabrina Ogando
    """
    employer_test_query = "En tant que nouvel RH au GIP-FCIP de l'académie de Toulouse, je souhaiterai bénéficier d'un compte recruteur sur le site Choisir le service public. Pouvez-vous me créer un chemin d'accès svp ? En vous remerciant,"

    input_query = employer_test_query # candidate_test_query # 
    
    print("input_query: ", input_query, sep='\n')
    print("AI Response: ", ai.response(input_query), sep='\n')

    