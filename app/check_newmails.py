import pandas as pd
from datetime import datetime

from emailbox.emailaccount import EmailAccount
from emailbox.emailaccount import CANDIDATE_EMAIL_USERNAME, CANDIDATE_EMAIL_PASSWORD
from emailbox.emailaccount import EMPLOYER_EMAIL_USERNAME, EMPLOYER_EMAIL_PASSWORD

from database.postgres import Postgres, DB_CONFIGS, DB_SCHEMA
from database.postgres import CANDIDATE_EMAIL_TABLE, CANDIDATE_RESPONSE_TABLE
from database.postgres import EMPLOYER_EMAIL_TABLE, EMPLOYER_RESPONSE_TABLE
from database.postgres import CET

from ai.ai_model import AIGenerative
from ai.ai_model import CANDIDATE_AI_CONFIGS, EMPLOYER_AI_CONFIGS

import os
from dotenv import load_dotenv

# Loading environment variables
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

import logging

# Create a log folder, if not exists
try:
    log_folder = os.path.join(os.path.dirname(__file__), "..", "logs")
    os.mkdir(log_folder)
except FileExistsError:
    pass

log_file = os.path.basename(__file__).rsplit(".")[0] + ".log"
logging.basicConfig(filename=os.path.join(log_folder, log_file),
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                    filemode='a') # (!!! IMPORTANT !!! we append a log file here)

logger = logging.getLogger(__name__)
logger.setLevel(os.environ.get("LOGLEVEL", "ERROR"))


assistances = [
    {
        "email_account": EmailAccount(CANDIDATE_EMAIL_USERNAME, CANDIDATE_EMAIL_PASSWORD),
        "db_schema": DB_SCHEMA,
        "email_table": CANDIDATE_EMAIL_TABLE,
        "response_table": CANDIDATE_RESPONSE_TABLE,
        "ai": AIGenerative(**CANDIDATE_AI_CONFIGS)
    },
    {
        "email_account": EmailAccount(EMPLOYER_EMAIL_USERNAME, EMPLOYER_EMAIL_PASSWORD),
        "db_schema": DB_SCHEMA,
        "email_table": EMPLOYER_EMAIL_TABLE,
        "response_table": EMPLOYER_RESPONSE_TABLE,
        "ai": AIGenerative(**EMPLOYER_AI_CONFIGS)
    }
]

postgres = Postgres(**DB_CONFIGS)


def main():
    logger.info("Start checking for new emails.")

    for assistance in assistances:
        # Load emails from a user account
        emails = assistance["email_account"].get_emails()

        if emails:
            emails_df = pd.DataFrame(emails)

            emails_df.fillna("-1", inplace=True)
            emails_df.replace("-1", None, inplace=True)

            database_emails_df = postgres.to_df(DB_SCHEMA, assistance.get("email_table"), columns=["uid"])

            # Choose ONLY NEW EMAILS (NOT YET PRESENTED IN a DB)
            if not (database_emails_df is None or database_emails_df.empty):
                emails_df = emails_df[~emails_df["uid"].isin(database_emails_df["uid"])]

            if not (emails_df is None or emails_df.empty):
                # Convert dataframe to list[dist]
                emails = emails_df.to_dict('records')

                logger.info("Generate AI response(s) for {} new email(s).".format(len(emails)))

                # Create responses and Generate AI response (!!!!!!!!!! MAPPING !!!!!!!!!!)
                responses = [{
                                "uid": email.get("uid"),
                                "response": assistance["ai"].response(input_text=email.get("cleaned_text_plain")),
                                "is_ok": None, # default value (!!! IMPORTANT !!!)
                                "ai_process_date": datetime.now(tz=CET), # a current datetime (!!! IMPORTANT !!!)
                            } for email in emails]

                # INSERT (emails, responses) INTO TABLES
                postgres.insert_emails(assistance["db_schema"], assistance["email_table"], emails)
                postgres.insert_responses(assistance["db_schema"], assistance["response_table"], responses)


if __name__=="__main__":
    main()