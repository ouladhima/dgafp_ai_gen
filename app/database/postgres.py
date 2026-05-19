import pandas as pd
import sqlalchemy
from sqlalchemy.exc import SQLAlchemyError, DBAPIError, OperationalError
from sqlalchemy import MetaData, select, update, text


import dateutil


import os, sys
from dotenv import load_dotenv

# Loading environment variables
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

import logging

logger = logging.getLogger(__name__)
logger.setLevel(os.environ.get("LOGLEVEL", "ERROR"))


# DATABASE CONFIGURATION
DB_CONFIGS = {
    "host": os.environ.get("POSTGRES_HOST"),
    "port": os.environ.get("POSTGRES_PORT"),
    "user": os.environ.get("POSTGRES_USER"),
    "password": os.environ.get("POSTGRES_PASSWORD"),
    "database": os.environ.get("POSTGRES_DB")
}

DB_SCHEMA = os.environ.get("POSTGRES_DB_SCHEMA")

CANDIDATE_EMAIL_TABLE = os.environ.get("POSTGRES_CANDIDATE_EMAIL_TABLE")
CANDIDATE_RESPONSE_TABLE = os.environ.get("POSTGRES_CANDIDATE_RESPONSE_TABLE")

EMPLOYER_EMAIL_TABLE = os.environ.get("POSTGRES_EMPLOYER_EMAIL_TABLE")
EMPLOYER_RESPONSE_TABLE = os.environ.get("POSTGRES_EMPLOYER_RESPONSE_TABLE")

# Set a time zone (for emails)
CET = dateutil.tz.gettz('CET')

class Postgres():
    """A Class to work with Postgres DB.
    Args:
    - user (str): an user name
    - password (str): an user password
    - host (str): a database host
    - port (int): a database port
    - database (str): the database to connect to
    """

    # @st.cache_resource(show_spinner=False) # TO DO
    def __init__(self, user: str, password: str, host: str, port: int, database: str) -> None:
        try:
            self._database_uri = "postgresql+psycopg2://{user}:{password}@{host}:{port}/{database}".format(
                                    user=user,
                                    password=password,
                                    host=host,
                                    port=port,
                                    database=database)
            
            # Test connections for liveness upon each checkout (pool_pre_ping=True)
            # Recycle/replace connections after the given number of seconds has passed (example: pool_recycle = 1*60*60 or 1 hour) 
            self.__engine = sqlalchemy.create_engine(self._database_uri, pool_pre_ping=True, pool_recycle=1*60*60)

        except (KeyError, SQLAlchemyError, DBAPIError, OperationalError) as e:
            logger.error("Could not create an engine to connect to POSTGRES DB. More details : %s", e)
    
    def __del__(self):
        try:
            self.__engine.dispose()
        except (SQLAlchemyError, DBAPIError, OperationalError) as e:
            logger.error("Could not dispose an engine to PostgreSQL. More details: %s" %e)

    def is_connected(self):
        """Test if connection is alive.
        """
        try:
            with self.__engine.connect() as conn:
                conn.scalar(select(1))
                return True
        except (SQLAlchemyError, DBAPIError, OperationalError) as e:
            logger.error("Could not connect to a Postgres DB. More details: %s", e)
    

    def __get_emails_responses(self, db_schema: str, email_table: str, response_table: str, email_status: str) -> pd.DataFrame:
        """Retrieve emails and its AI responses.

        Args:
        - db_schema (str): a database schema, if exists
        - email_table (str): a email table name
        - response_table (str): a response table name
        - email_status (str): the status of emails to load

        Return:
        - df (pd.DataFrame): a Pandas DataFrame
        """

        email_table = '{}.{}'.format(db_schema, email_table) if db_schema else email_table
        response_table = '{}.{}'.format(db_schema, response_table) if db_schema else response_table

        # The list of 'where_conditions' for SQL query
        where_conditions = {
            "is_received": "t2.send_date is NULL AND t2.delete_date is NULL and t2.is_reviewed_later is False",
            "is_reviewed_later": "t2.send_date is NULL AND t2.delete_date is NULL and t2.is_reviewed_later is True",
            "is_processed": "t2.send_date is NOT NULL",
            "is_removed": "t2.delete_date is NOT NULL"
        }

        try: 
            # Select the correct 'where_condition'
            condition = where_conditions[email_status]
        except KeyError:
            condition = where_conditions["is_received"]
            logger.error(f"""Received the unknown 'email_status': %s. The available values: %s.
                         The default value ('is_received') has been applied in a SQL query.""", email_status, list(where_conditions.keys()))

        try:
            with self.__engine.connect() as conn:
                query = """SELECT
                            t1.uid,
                            t1.message_id,
                            t1.in_reply_to,
                            t1.references,
                            t1.from_addr,
                            t1.to_addr,
                            t1.date,
                            t1.subject,
                            t1.text_plain,
                            t1.cleaned_text_plain,
                            t1.reference_offer,
                            t1.attachment_mail,
                            t2.response,
                            t2.is_ok,
                            t2.is_reviewed_later
                           FROM {email_table} AS t1
                           INNER JOIN {response_table} AS t2
                           ON t1.uid = t2.uid
                           WHERE {condition}
                           ORDER BY t1.uid ASC;
                        """.format(schema=db_schema,
                                email_table=email_table,
                                response_table=response_table,
                                condition=condition)
                return pd.read_sql(query, conn)
        except (ValueError, SQLAlchemyError, DBAPIError, OperationalError) as e:
            logger.error(f"Could not load emails into a Pandas DataFrame. More details: %s", e)


    def load_emails_responses_df(self, db_schema: str, email_table: str, response_table: str, email_status: str)-> pd.DataFrame:
        """Load emails and its responses.

        Args:
        - db_schema (str): a database schema, if exists
        - email_table (str): an email table name
        - response_table (str): a response table name
        - email_status (str): the status of emails to load

        Return:
        - pd.DataFrame: a Pandas DataFrame

        """
        return self.__get_emails_responses(db_schema, email_table, response_table, email_status)



    def load_emails_responses(self, db_schema: str, email_table: str, response_table: str, email_status: str)-> list[dict]:
        """Load unanswered emails and AI response as a list[dict]. 
        Adapt fields names for visualisation.

        Args:
        - db_schema (str): a database schema, if exists
        - email_table (str): a email table name
        - response_table (str): a response table name

        Return:
        - emails_responses (List[Dict])

        """

        emails_df = self.__get_emails_responses(db_schema, email_table, response_table, email_status)
           
        # Convert dataframe to List[Dist]
        emails = emails_df.to_dict('records') if not (emails_df is None or emails_df.empty) else []

        # Adapt fields names !!!!!!!!!!!!!! MAPPING !!!!!!!!!!!!!!
        emails = [{
                    "uid": email.get("uid"),
                    "message_id": email.get("message_id"),
                    "in_reply_to": email.get("in_reply_to"),
                    "references": email.get("references"),
                    "from": email.get("from_addr"),
                    "to": email.get("to_addr"),
                    "date": email.get("date").tz_convert(CET).strftime("%A, %d %b %Y %H:%M:%S %z"), # (example: 'Thu, 22 Feb 2024 21:32:51 +0100') 
                    "subject": email.get("subject"),
                    "text_plain": email.get("text_plain"),
                    "cleaned_text_plain": email.get("cleaned_text_plain"),
                    "reference_offer": email.get("reference_offer"),
                    "attachment_mail": email.get("attachment_mail"),
                    "response": email.get("response") # this is a AI response
        } for email in emails]

        return emails
    
    
    def to_df(self, db_schema: str, table: str, columns: list[str]) -> pd.DataFrame:
        """Load selected table columns into a Pandas dataframe.
        Args:
        - db_schema (str): a database schema, if exists
        - table (str): a table name
        - columns (list[str]): a list of columns to load from a table

        Return:
        - df (pd.DataFrame): a Pandas DataFrame 

        """
        table = '{}.{}'.format(db_schema, table) if db_schema else table
        try:
            # Load selected table columns into a Pandas dataframe
            with self.__engine.connect() as conn:
                query = """SELECT {columns} FROM {table}
                        """.format(schema=db_schema,
                                table=table,
                                columns=','.join(columns))
                return pd.read_sql(query, conn)
        except (ValueError, SQLAlchemyError, DBAPIError, OperationalError) as e:
            logger.error(f"Could not load selected table columns into a Pandas dataframe. More details: %s", e)


    def insert_emails(self, db_schema: str, table: str, emails: list[dict]):
        """Insert emails into an email table.
        
        Args:
        - db_schema (str): a database schema, if exist
        - table (str): a table name
        - emails (list[dict]): a list of emails (dict) to insert.
        """

        # Put emails into a table schema (!!!!!!!!!! MAPPING !!!!!!!!!!)
        emails_df = pd.DataFrame({
                        "uid" : email.get("uid"),
                        "message_id": email.get("message_id"),
                        "in_reply_to": email.get("in_reply_to"),
                        "references": email.get("references"),
                        "from_addr": email.get("from"),
                        "to_addr": email.get("to"),
                        "is_received_from_robot": email.get("is_received_from_robot"),
                        "date": dateutil.parser.parse(email.get("date"), tzinfos = {'CET': CET}), # TO DO !!!!!!!!!!!!!!!
                        "subject": email.get("subject"),
                        "text_plain": email.get("text_plain"),
                        "cleaned_text_plain": email.get("cleaned_text_plain"),
                        "reference_offer": email.get("reference_offer"),
                        "attachment_mail": email.get("attachment_mail"),
        } for email in emails)

        self.__insert_df(db_schema, table, emails_df)

    def insert_responses(self, db_schema: str, table: str, responses: list[dict]):
        """Insert responses into a response table.
        
        Args:
        - db_schema (str): a database schema, if exist
        - table (str): a table name
        - responses (list[dict]): a list of responses (dict) to insert.
        """

        # Put to a table schema and Generate AI response (!!!!!!!!!! MAPPING !!!!!!!!!!)
        response_df = pd.DataFrame(responses)

        self.__insert_df(db_schema, table, response_df)


    def __insert_df(self, db_schema: str, table: str, df: pd.DataFrame):
        """Write a Pandas dataframe into a table.

        Args:
        - db_schema (str): a database schema, if exists
        - table (str): a table name
        - df (pd.DataFrame): a Pandas dataframe
        """
        
        def do_nothing_on_duplicate(table, conn, keys, data_iter):
            """Do nothing on duplicate index_element.
            
            See more: 
             - https://pandas.pydata.org/docs/user_guide/io.html#io-sql-method
             - https://docs.sqlalchemy.org/en/20/dialects/postgresql.html#insert-on-conflict-upsert
            """
            """
            insert_stmt = postgresql.insert(table.table).values(list(data_iter))
            on_duplicate_key_stmt = insert_stmt.on_duplicate_key_update(insert_stmt.inserted)
            conn.execute(on_duplicate_key_stmt)

            insert_stmt = postgresql.insert(table).values(data_iter)
            do_nothing_stmt = insert_stmt.on_conflict_do_nothing(index_elements=['uid'])
            conn.execute(do_nothing_stmt)
            """
            if table.schema:
                table_name = '{}.{}'.format(table.schema, table.name)
            else:
                table_name = table.name
            
            columns = ', '.join(['"{}"'.format(k) for k in keys])
            values_template = ",".join("%s" for k in keys)
            index_element = 'uid'

            with conn.connection.cursor() as cur:
                sql = 'INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) DO NOTHING'.format(
                    table_name, columns, values_template, index_element)

                cur.executemany(sql, data_iter)
       

        if df is not None and not df.empty:
            try:
                # Do not write DataFrame index as column (index=False)
                # Pass multiple values in a single INSERT clause (method='multi')
                # Insert new values to the existing table (if_exists='append')
                # Specify the number of rows in each batch to be written at a time. By default, all rows will be written at once
                # chunksize:int, optional
                
                with self.__engine.connect() as con:
                    df.to_sql(table, con=con, schema=db_schema, index=False, chunksize = None, if_exists='append', method = do_nothing_on_duplicate)
                    logger.info("Completed 'INSERT DATA' into a table `%s`." %table)
            except (SQLAlchemyError, DBAPIError, OperationalError) as e:
                con.rollback()
                logger.error("Could not insert data into a table `%s`. More details: %s" %(table, e))
    

    def update_row(self, db_schema: str, table: str, values: dict):
        """Update the values of a row into a table.

        Args:
        - db_schema (str): a database schema, if exists
        - table (str): a table name
        - values (dict): a pairs of {key: values} to update
        """
        try:
            with self.__engine.connect() as con:
                # initialize the Metadata Object
                meta = MetaData(schema=db_schema)
                MetaData.reflect(meta, bind=con)

                # list all tables from DB_SCHEMA
                # print("tables:", meta.tables.keys())

                full_tablename = f"{db_schema}.{table}"

                # Get the table from the Metadata object
                TABLE = meta.tables[full_tablename]

                # UPDATE VALUES
                stmt = (update(TABLE).
                        where(TABLE.c.uid == int(values.get("uid"))).
                        values({k:v for k,v in values.items() if k !="uid"}) 
                )
            
                con.execute(stmt)
                con.commit()
        except (KeyError, SQLAlchemyError, DBAPIError, OperationalError) as e:
            con.rollback()
            logger.error("Could not update data into a table `%s`. More details: %s" %(table, e))
    

    def run_query(self, query):
        """Run a SQL query to fetch data from a DB.
        Args:
        - query (str): a SQL query
        """
        try:
            with self.__engine.connect() as conn:
                txt_query = sqlalchemy.text(query)
                result = conn.execute(txt_query)
                return result.fetchall()
        except (SQLAlchemyError, DBAPIError, AttributeError) as e:
            conn.rollback()
            logger.error("Could not fetch data from a Postgres. More details: %s", e)
            

if __name__ == '__main__':
    # ################################ #
    #       Postgres Test              #
    # ################################ #
    
    postgres = Postgres(**DB_CONFIGS)

    email_table = CANDIDATE_EMAIL_TABLE
    response_table = CANDIDATE_RESPONSE_TABLE

    print(postgres.load_emails_responses(DB_SCHEMA, email_table, response_table, email_status="is_received"))


    

    
    