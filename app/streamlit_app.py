#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import logging
from dotenv import load_dotenv

import pandas as pd

import hmac
import streamlit as st
import extra_streamlit_components as stx
from st_aggrid import AgGrid, GridOptionsBuilder, GridUpdateMode, DataReturnMode

# import streamlit_scrollable_textbox as scr

# from annotated_text import annotated_text, annotation

# from streamlit_autorefresh import st_autorefresh
# from st_btn_group import st_btn_group

import locale
from datetime import datetime
import dateutil
from dateutil.relativedelta import relativedelta
import pytz
import json

from PIL import Image
import base64

from emailbox.emailaccount import EmailAccount
from emailbox.emailaccount import CANDIDATE_EMAIL_USERNAME, CANDIDATE_EMAIL_PASSWORD
from emailbox.emailaccount import EMPLOYER_EMAIL_USERNAME, EMPLOYER_EMAIL_PASSWORD
from emailbox.emailaccount import RECIPIENT_EMAIL_USERNAME

from database.postgres import Postgres, DB_CONFIGS, DB_SCHEMA
from database.postgres import CANDIDATE_EMAIL_TABLE, CANDIDATE_RESPONSE_TABLE
from database.postgres import EMPLOYER_EMAIL_TABLE, EMPLOYER_RESPONSE_TABLE

from ai.ai_model import AIGenerative
from ai.ai_model import CANDIDATE_AI_CONFIGS, EMPLOYER_AI_CONFIGS

import re
import subprocess

# Loading environment variables
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

# Create a log folder, if not exists
try:
    log_folder = os.path.join(os.path.dirname(__file__), "..", "logs")
    os.mkdir(log_folder)
except FileExistsError:
    pass

log_file = os.path.basename(__file__).rsplit(".")[0] + ".log"
logging.basicConfig(filename=os.path.join(log_folder, log_file),
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                    filemode='w')

logger = logging.getLogger(__name__)
logger.setLevel(os.environ.get("LOGLEVEL", "ERROR"))

img_folder = os.path.join(os.path.dirname(__file__), "img")

try:
    # Load an Application Icon
    icon_file = 'choisir_service_public.png'

    ICON_PATH = os.path.join(img_folder, icon_file)
    ICON_IMG = Image.open(ICON_PATH)

    with open(ICON_PATH, "rb") as f:
        image_base64 = base64.b64encode(f.read()).decode()

        # html_img = f"<a href='{link}'><img src='data:image/png;base64,{image_base64}'></a>" 
        html_img = f"""<img align="right" src="data:image/png;base64,{image_base64}" style="vertical-align:top;width:30%;">"""

        # html_img = f"""<p style="text-align:right;vertical-align:top;width:30%;"><img src="data:image/png;base64,{image_base64}""></p>"""

except FileNotFoundError as e:
    logger.error("Could not load an Application Icon. More details: %s", e)
    html_img = None # default value (no Application Icon will be displayed on interface)


# EMAIL AUTOREFRESH INTERVAL in MINUTES (to check new emails)
# try:
#    AUTOREFRESH_INTERVAL_IN_MINUTES = int(os.environ.get("AUTOREFRESH_INTERVAL_IN_MINUTES")) # in minutes
#except ValueError as e:
#    logger.error("Could not load the environement variable 'AUTOREFRESH_INTERVAL_IN_MINUTES'. More details: %s" %e)


# Set a time zone (for emails)
CET = dateutil.tz.gettz('CET')

# Set local language to display (date, calendrier, ...) in Streamlit (also need the file: packages.txt)
locale.setlocale(locale.LC_ALL, "fr_FR.UTF-8")

candidate_account = EmailAccount(CANDIDATE_EMAIL_USERNAME, CANDIDATE_EMAIL_PASSWORD)
employer_account = EmailAccount(EMPLOYER_EMAIL_USERNAME, EMPLOYER_EMAIL_PASSWORD)

postgres = Postgres(**DB_CONFIGS)


def check_password():
    """
    Displays a login form and checks whether the entered password is correct.

    Returns:
        bool: True if the user entered the correct username and password, False otherwise.
    """

    def display_login_form():
        """
        Displays a login form with username and password input fields.
        """
        st.set_page_config(page_title="CSP - IA générative",  page_icon=":email:", layout="centered")
        with st.form("Credentials"):
            st.text_input("Nom de l'utilisateur:", key="username")
            st.text_input("Mot de passe:", type="password", key="password")
            st.form_submit_button("Se connecter", on_click=password_entered)

    def password_entered():
        """
        Checks whether the entered password is correct and updates the session state accordingly.
        """        
        if st.session_state["username"] in st.secrets["passwords"] and \
            hmac.compare_digest(
                st.session_state["password"],
                st.secrets.passwords[st.session_state["username"]],
        ):
            st.session_state["password_correct"] = True
            del st.session_state["password"]  # Don't store the username or password.
            del st.session_state["username"]
        else:
            st.session_state["password_correct"] = False

    # Return True if the username + password is validated.
    if st.session_state.get("password_correct", False):
        return True

    # Show inputs for username + password.
    display_login_form()
    if "password_correct" in st.session_state:
        st.error("😕 Le nom de l'utilisateur (ou le mot de passe) n'est pas correct.")
    return False

def on_select_new_mail():
    """
    Resets session state variables related to email selection and response editing when a new email is selected.
    """
    # Init 'edited_response' (Streamlit Weadget)
    if "edited_response" in st.session_state:
       del st.session_state["edited_response"]

    # Init 'feedback' button (Streamlit Weadget)
    if "feedback" in st.session_state:
        st.session_state["feedback"] = None

    # Init 'is_remove_validated' 
    if "is_remove_validated" in st.session_state:
        del st.session_state["is_remove_validated"]


def on_change_emailbox():
    """
    Resets session state variables when the email box is changed.

    Also applies the actions of 'on_select_new_mail' to reset the email selection state.
    """
    if "email_account" in st.session_state:
        del st.session_state["email_account"]
    
    if "emails_df" in st.session_state:
        del st.session_state["emails_df"]

    if "review_later_emails_df" in st.session_state:
        del st.session_state["review_later_emails_df"]

    if "processed_emails_df" in st.session_state:
        del st.session_state["processed_emails_df"]

    if "removed_emails_df" in st.session_state:
        del st.session_state["removed_emails_df"]
    
    # Apply 'on_select_new_mail' actions
    on_select_new_mail()


def on_click_logout():
    """
    Logs out the user by deleting the 'password_correct' key from the session state.

    Also applies the actions of 'on_change_emailbox' to reset the email box state.
    """
    if "password_correct" in st.session_state:
        del st.session_state["password_correct"]

    # Apply 'on_change_emailbox' actions
    on_change_emailbox()
    

def on_change_response():
    """
    Updates the response of the selected email based on the uid when the response is edited.

    Updates the 'response' field of the selected email in the corresponding DataFrame in the session state.
    """
    if "selected_uid" in st.session_state and st.session_state["selected_uid"] is not None:
        source_df = "emails_df"  # valeur par défaut

        if st.session_state["chosen_tab"] == '2':
            source_df = "review_later_emails_df"

        # Retrieve the source DataFrame
        df = st.session_state[source_df]
        # Find the index of the selected email
        email_idx = df[df['uid'] == st.session_state['selected_uid']].index
        if not email_idx.empty:
            st.session_state[source_df].loc[email_idx, 'response'] = st.session_state["edited_response"]


@st.dialog("Information") #
def info_pop_up(message: str):
    """
    Displays an informational message in a pop-up dialog.

    Args:
        message (str): The message to display.
    """
    st.info(message, icon="ℹ️")


@st.dialog("Information") #
def alerte_pop_up(message: str):
    """
    Displays an alert message in a pop-up dialog when a user decides to remove a message.

    Args:
        message (str): The alert message to display.
    """
    if st.session_state.get('selected_uid') is not None:
        st.error(message, icon="⚠️")
        col1, col2 = st.columns([0.85, 0.15], gap="small")

        st.session_state["is_remove_validated"] = False
        
        if col1.button("Oui"):
            st.session_state["is_remove_validated"] = True
            st.rerun()
        
        if col2.button("Non", type="primary"):
            st.rerun()

def get_sorted_df(df_name, ascending_order, apply_retention=False):
    """
    Sorts a DataFrame by the 'date' column in ascending or descending order, and applies a retention filter if specified.

    Args:
        df_name (str): The name of the DataFrame in the session state to sort.
        ascending_order (bool): True for ascending order (oldest first), False for descending order (newest first).
        apply_retention (bool): If True, applies a retention filter to the DataFrame.

    Returns:
        pd.DataFrame: The sorted (and possibly filtered) DataFrame.
    """
    df = st.session_state[df_name]
    df = df.sort_values(by='date', ascending=ascending_order)
    if apply_retention:
        df = apply_retention_filter(df)
    return df

def apply_retention_filter(df, months=24):
    """
    Applies a rolling retention filter on the DataFrame based on the specified number of months.

    Args:
        df (pd.DataFrame): The DataFrame to filter.
        months (int): The number of months for the retention period (default 24).

    Returns:
        pd.DataFrame: The filtered DataFrame.
    """
    # Ensure that the 'date' column is in datetime format
    df['date'] = pd.to_datetime(df['date'])

    # Ensure that 'date' is timezone-aware (UTC)
    if df['date'].dt.tz is None:
        df['date'] = df['date'].dt.tz_localize('UTC')

    # Calculate the retention cutoff date with the UTC timezone
    cutoff_date = datetime.now(pytz.UTC) - relativedelta(months=months)

    # Apply the retention filter
    df_filtered = df[df['date'] >= cutoff_date]

    return df_filtered

def on_run_check_newmails():
    with st.spinner("Récupération des mails en cours, cela peut prendre quelques minutes... Le temps d'un café ;) "):
        subprocess.run(["python3", "app/check_newmails.py"])
    st.success("Chargement de mails terminé!")
            
def main():
    """
    Main function that runs the Streamlit application.

    Handles user authentication, email selection and display, response generation, and various user actions.
    """
    # ############################# #
    #      User Authentication      #
    # ############################# #
    # Check a password (the login page)
    if not check_password():
        st.stop()

    # The main application (after the login page)
    st.set_page_config(page_title="DGAFP - IA générative",  page_icon="✉️", layout="wide", menu_items=None) # page_icon=":newspaper:", ":scroll:", ":outbox_tray:", "incoming_envelope:", ":left_speech_bubble:"

    # ############################# #
    #     Layout Initialization     #
    # ############################# #
    with st.container(border=False):
        emailbox_col, logout_col, info_col, logo_col = st.columns(spec=[0.3, 0.1, 0.35, 0.25], gap="small")
        with emailbox_col:
            chosen_emailbox = st.radio(":email: Choisissez la boite aux mails:", options=["Assistance Candidat", "Assistance Employeur"], 
                              key="emailbox",
                              on_change=on_change_emailbox,
                              horizontal=True, label_visibility="collapsed")
        with logout_col:
            col_logout, col_checkmail = st.columns(2, gap="small")    
            with col_logout:
                st.button("⏏", help="Se déconnecter", type="primary", on_click=on_click_logout, key="is_logout")
            with col_checkmail:
                st.button("📧", help="Recharger les nouveaux mail", type="secondary", on_click=on_run_check_newmails, key="is_check_newmails")

        
        # with info_col:
            # Run the autorefresh every AUTOREFRESH_INTERVAL_IN_MINUTES
            # autorefresh_count = st_autorefresh(interval=AUTOREFRESH_INTERVAL_IN_MINUTES*60*1000, limit=None, debounce=True)
            # autorefresh_count = 1
        
        with logo_col:
            # st.image(ICON_IMG, width=100)
            if html_img:
                st.markdown(html_img, unsafe_allow_html=True)
    
    # ############################# #
    #     Email Account Selection   #
    # ############################# #
    # Determine the email account, tables, and AI model based on the chosen email box
    if chosen_emailbox == "Assistance Candidat":
        email_account = candidate_account
        email_table = CANDIDATE_EMAIL_TABLE
        response_table = CANDIDATE_RESPONSE_TABLE
        ai = AIGenerative(**CANDIDATE_AI_CONFIGS)
    else:
        email_account = employer_account
        email_table = EMPLOYER_EMAIL_TABLE
        response_table = EMPLOYER_RESPONSE_TABLE
        ai = AIGenerative(**EMPLOYER_AI_CONFIGS)
    
    if "email_account" not in st.session_state:
        st.session_state["email_account"] = email_account

    # ############################# #
    #    DataFrames Initialization  #
    # ############################# #
    # Init (newly) received emails
    if "emails_df" not in st.session_state:
        # Load emails + AI responses from a Postgres DB
        st.session_state["emails_df"] = postgres.load_emails_responses_df(DB_SCHEMA, email_table, response_table, email_status="is_received")

    # Init emails to be reviewed later
    if "review_later_emails_df" not in st.session_state:
        st.session_state["review_later_emails_df"] = postgres.load_emails_responses_df(DB_SCHEMA, email_table, response_table, email_status="is_reviewed_later")

    # Init processed (or responded) emails
    if "processed_emails_df" not in st.session_state:
        st.session_state["processed_emails_df"] = postgres.load_emails_responses_df(DB_SCHEMA, email_table, response_table, email_status="is_processed")

    # Init removed (or not responded) emails
    if "removed_emails_df" not in st.session_state:
        st.session_state["removed_emails_df"] = postgres.load_emails_responses_df(DB_SCHEMA, email_table, response_table, email_status="is_removed")

   
    # Init autorefresh_count
    # if "autorefresh_count" not in st.session_state:
    #    st.session_state["autorefresh_count"] = autorefresh_count

    # print('AUTOREFRESH_INTERVAL_IN_MINUTES:', AUTOREFRESH_INTERVAL_IN_MINUTES)
    # print('autorefresh_count: ', autorefresh_count)
    # print('st.session_state["autorefresh_count"]: ', st.session_state["autorefresh_count"])
    
    # if "autorefresh_count" in st.session_state and st.session_state["autorefresh_count"] != autorefresh_count:

    #    # Update the stored 'autorefresh_count'
    #    st.session_state["autorefresh_count"] = autorefresh_count
    # ############################# #
    #   Compute Email Statistics    #
    # ############################# #
    # Compute the number of emails to process
    nb_emails = len(st.session_state["emails_df"])

    # Compute the number of emails to review later
    nb_review_later_emails = len(st.session_state["review_later_emails_df"])
    
    # Compute the number of processed emails
    nb_processed_emails = len(st.session_state["processed_emails_df"])

    # Compute the number of removed (or not responded) emails
    df_removed_filtered = get_sorted_df("removed_emails_df", ascending_order=False, apply_retention=True)
    nb_removed_emails = len(df_removed_filtered)

    # ############################# #
    #         Tab Navigation        #
    # ############################# #
    # Create the tab bar
    with st.container(border=False):
        chosen_tab = stx.tab_bar(data=[
                    stx.TabBarItemData(id=1, title=f"✉️ À traiter: {nb_emails}", description=None),
                    stx.TabBarItemData(id=2, title=f"⌛ En cours de traitement: {nb_review_later_emails}", description=None),
                    stx.TabBarItemData(id=3, title=f"✅ Traité(s): {nb_processed_emails}", description=None),
                    stx.TabBarItemData(id=4, title=f"🚫 Ne pas répondre: {nb_removed_emails}", description=None), # f"🗑️ Supprimé:"
            ], default=1)

    if chosen_tab == '1':
        # Sort emails by 'date' oldest first
        df = get_sorted_df("emails_df", True)
    elif chosen_tab == '2':
        # Sort emails by 'date' oldest first
        df = get_sorted_df("review_later_emails_df", True)
    elif chosen_tab == '3':
        # Sort emails by 'date' newest first and apply a retention filter
        df = get_sorted_df("processed_emails_df", False, True)
    elif chosen_tab == '4':
        # Sort emails by 'date' newest first and apply a retention filter
        df = get_sorted_df("removed_emails_df", False, True)
    else:
        pass
    
    # Keep "chosen_tab" in st.session_state
    st.session_state["chosen_tab"] = chosen_tab

    # ############################# #
    #   Email Selection and Display #
    # ############################# #
    # Create columns for email selection and content display
    selection_col, content_col = st.columns([0.2, 0.8])
     
    with selection_col:
        if not df.empty:
            # Reset the DataFrame index to create an 'index' column containing the original indices
            df_reset = df.reset_index()
            # Select the 'uid', 'date', and 'subject' columns in the desired order
            df_display = df_reset[['uid', 'date', 'subject']]

            # Build the grid options from the DataFrame
            gb = GridOptionsBuilder.from_dataframe(df_display)
            # Hide the 'uid' column (used internally for selection)
            gb.configure_column("uid", hide=True)
            # Configure the 'date' column
            gb.configure_column(
                "date",
                header_name="🗓️ Date",
                width=90,
                type=["dateColumnFilter", "customDateTimeFormat"],
                custom_format_string='dd/MM/yyyy',
                suppressSizeToFit=True
            )
            # Configure the 'subject' column
            gb.configure_column(
                "subject",
                header_name="📁 Messages à sélectionner:",
                width=400,
                wrapText=True,
                autoHeight=True
            )
            # Configure single-row selection without checkboxes
            gb.configure_selection(selection_mode='single', use_checkbox=False)
            # Enable sorting and filtering on all columns by default
            gb.configure_default_column(sortable=True, filter=True)
            # Set grid layout options
            gb.configure_grid_options(domLayout='normal')

            # Build the grid options
            grid_options = gb.build()

            # Display the grid with the configured options, capturing selection changes
            grid_response = AgGrid(
                df_display,
                gridOptions=grid_options,
                update_mode=GridUpdateMode.SELECTION_CHANGED,
                data_return_mode=DataReturnMode.FILTERED_AND_SORTED,
                fit_columns_on_grid_load=True,
                height=570,
                reload_data=False,
                allow_unsafe_jscode=True
            )

            # If a row is selected, store its uid in session state and handle selection change
            if grid_response['selected_rows'] is not None and len(grid_response['selected_rows']) > 0:
                selected_row = grid_response['selected_rows'].iloc[0]
                current_selected_uid = selected_row['uid']
                
                # Vérifiez si la sélection a changé
                if st.session_state.get('selected_uid') != current_selected_uid:
                    st.session_state['selected_uid'] = current_selected_uid
                    on_select_new_mail()
                else:
                    st.session_state['selected_uid'] = current_selected_uid
            else:
                st.session_state['selected_uid'] = None
        else:
            st.write("Aucun message à afficher.")
            st.session_state['selected_uid'] = None


        # Retrieve the selected email using df.loc[]
        if st.session_state['selected_uid'] is not None:
            selected_email = df[df['uid'] == st.session_state['selected_uid']].iloc[0]
        else:
            selected_email = None


    with content_col:
        if selected_email is None:
            st.markdown("<div style='text-align: center; font-size:150%;'>Veuillez sélectionner un message</div>", unsafe_allow_html=True)
        
        else:
            # Traiter le champ attachment_mail qui est stocké sous forme de JSON
            attachment_data = selected_email.get('attachment_mail')
            attachment_display = "Aucune pièce jointe"
            if attachment_data:
                try:
                    attachments = json.loads(attachment_data)
                    if isinstance(attachments, list) and attachments:
                        # Créer un lien cliquable pour chaque URL
                        attachment_display = "<br>".join([f"[{url}]({url})" for url in attachments])
                    else:
                        attachment_display = attachments
                except Exception as e:
                    attachment_display = attachment_data
            with st.container(height=250):  
                # Display email content
                text_content = selected_email.get('text_plain')
                inline_images = selected_email.get('inline_images', {})
                displayed_content = text_content
                
                if not selected_email.get('is_received_from_robot') and inline_images:
                    for cid, img_data in inline_images.items():
                        # Extraire la partie avant le '@'
                        cid_core = cid.split('@')[0]
                        # La regex recherche une chaîne qui commence par [cid: suivie du cid_core et éventuellement d'autres caractères jusqu'à ]
                        cid_pattern = re.compile(rf'\[cid:{re.escape(cid_core)}[^\]]*\]', re.IGNORECASE)
                        base64_image = base64.b64encode(img_data['data']).decode()
                        img_tag = f'<img src="data:{img_data["ctype"]};base64,{base64_image}" style="max-width: 300px; margin: 10px;">'
                        displayed_content = cid_pattern.sub(img_tag, displayed_content)
                        def replace_cid(match):
                            placeholder = match.group(0)  # ex: "[cid:image001.png@01DB9E6C.F92A30F0]"
                            # Extraire le contenu entre [cid: et ]
                            m = re.search(r'\[cid:(.*?)\]', placeholder, re.IGNORECASE)
                            if m:
                                cid_placeholder = m.group(1)
                                placeholder_core = cid_placeholder.split('@')[0]  # par ex. "image001.png"
                                # Parcourir les images extraites
                                for cid, img_data in inline_images.items():
                                    cid_core = cid.split('@')[0]  # par ex. "image001.jpg"
                                    # Si les parties communes (sans extension) correspondent ou sont très similaires
                                    if cid_core.split('.')[-1] == placeholder_core.split('.')[-1] or cid_core.startswith(placeholder_core[:-4]):
                                        base64_image = base64.b64encode(img_data['data']).decode()
                                        return f'<img src="data:{img_data["ctype"]};base64,{base64_image}" style="max-width: 300px; margin: 10px;">'
                            return placeholder                        

                        displayed_content = re.sub(r'\[cid:[^\]]+\]', replace_cid, displayed_content)
                

                st.markdown(f"""**De:** {selected_email.get('from_addr')}  <br>
                                **Date:** {selected_email.get('date')}   <br>
                                **Objet:** {selected_email.get('subject')}   <br>
                                **Reference:** {selected_email.get('reference_offer')}  <br>
                                **Pièce Jointe:** {attachment_display}   <br><br>
                                {displayed_content}"""
                                , unsafe_allow_html=True)
            
            
            with st.container(border=True, height=300):
                if chosen_tab in {'1', '2'}:
                    response_col, buttons_col = st.columns([0.83, 0.17])
          
                    # Get an AI response
                    response = selected_email.get("response")

                    with response_col:
                        # Display an AI response (to edit)             
                        st.text_area("Réponse générée par l'IA:", value=response, on_change=on_change_response, height=230, key="edited_response")
                        # add widget for PJ
                    email_col, attachment_col = st.columns([0.6, 0.4])

                    with email_col:
                        # Champ pour entrer les adresses emails
                        email_addresses = st.text_input("Entrez les adresses e-mails (séparées par des virgules)")
                        
                        with attachment_col:
                            # Déjà existant : widget pour télécharger des fichiers joints
                            uploaded_files = st.file_uploader(
                                "Ajouter des pièces jointes", 
                                type=["pdf", "png", "jpg", "doc", "docx", "txt"], 
                                accept_multiple_files=True, 
                                key="attachments"
                            )

                        # Bouton pour envoyer l'email aux adresses spécifiées
                        if st.button("Transférer l'email aux adresses") and email_addresses:
                            # Récupère les adresses sous forme de liste
                            email_list = [email.strip() for email in email_addresses.split(',')]

                            if selected_email is not None:
                                # Envoie l'email
                                with st.spinner("Envoi de l'email..."):
                                    email_account.reply(
                                        uid=selected_email["uid"],
                                        message_id=selected_email.get("message_id"),
                                        in_reply_to=selected_email.get("in_reply_to"),
                                        references=selected_email.get("references"),
                                        to_addrs=email_list,  # Envoi à toutes les adresses listées
                                        subject=f'Fwd: {selected_email.get("subject")}',
                                        content=selected_email.get("text_plain"),  # Utilise le texte du mail
                                        attachments=uploaded_files
                                    )
                                st.success("Email transféré avec succès!")

                            else:
                                st.error("Aucun email sélectionné pour le transfert.")



            
                    with buttons_col:
                        # Check if an AI response has just been regenerated AND a 'feedback' button has already displayed
                        if  (
                                "is_regen_response" in st.session_state and st.session_state["is_regen_response"] is True and
                                "feedback" in st.session_state
                            ):
                            # Init 'feedback' button
                            st.session_state["feedback"] = None

                        # Display a feedback button
                        st.radio("Evaluation de la réponse d'IA: ", options=[True, False], index=None,
                                                    format_func=lambda option: "✔️" if option else "❌",
                                                    horizontal=True, label_visibility="collapsed",
                                                    key="feedback")
                        
                        
                        st.button("Régénérer", key="is_regen_response")
                        st.button("Répondre", type="primary", key="is_process")  # help="Traiter un message et envoyer la réponse"

                        if chosen_tab == '1':
                            st.button("⌛ Mettre en attente", key="is_review_later") # help="A revoir un message plus tard"
                        
                        if st.button("🚫 Ne pas répondre", key="is_remove"): # help="Ne pas répondre au message" ("🗑️ Supprimé" help="Supprimer le message")
                            if selected_email is None:
                                # Display an INFO MESSAGE
                                info_pop_up("Aucun message n'est selectionné")
                            else:
                                    st.session_state["is_remove_validated"] = True
                                    st.rerun()
                                #alerte_pop_up("Souhaitez-vous vraiment ne pas répondre au message ?") # "Souhaitez-vous vraiment supprimer le message ?"
                        
                elif chosen_tab == '3':
                    if selected_email is None:
                        response = """Veuillez selectionner un message""" # No email selected
                    else:
                        response = f'Réponse envoyée:'

                        if selected_email.get("response"):
                            # Add a response
                            response += f'\n\n{selected_email.get("response")}'

                    # Display an AI response (no edit) 
                    # scr.scrollableTextbox(response, fontFamily='Helvetica', height=230)
                    st.markdown(response)
                elif chosen_tab == '4':
                    if selected_email is None:
                        response = """Veuillez selectionner un message""" # No email selected

                        # Display an AI response (no edit) 
                        # scr.scrollableTextbox(response, fontFamily='Helvetica', height=230)
                        st.markdown(response)
                    else:
                        response = f'Réponse non-envoyée:'

                        if selected_email.get("response"):
                            # Add a response
                            response += f'\n\n{selected_email.get("response")}'

                        response_col, buttons_col = st.columns([0.83, 0.17])
                    
                        with response_col:
                            with st.container(height=250, border=True):
                                # Display an AI response (no edit) 
                                # scr.scrollableTextbox(response, fontFamily='Helvetica', height=230)
                                st.markdown(response)

                        with buttons_col:
                            st.button("Restaurer", type="primary", key="is_restore") # help="Réstorer le message"
                else:
                    pass                
        
    # ############################### # 
    #     Process a button action     #
    # ############################### #    
    if "is_regen_response" in st.session_state and st.session_state["is_regen_response"] is True:
        if selected_email is None:
            # Display an INFO MESSAGE
            info_pop_up("Aucun message n'est selectionné")
        else:
            with info_col:
                with st.spinner("La réponse de l'IA est en train d'être générée..."):
                    # Regenerate an AI Response
                    selected_email["response"] = ai.response(selected_email.get('cleaned_text_plain'))
                    
                    # Init value (!!! IMPORTANT !!!)
                    selected_email["is_ok"] = None 
                
            # Update 'emails_df'
            selected_index = st.session_state["emails_df"].index[st.session_state["emails_df"]["uid"] == st.session_state['selected_uid']][0]

            st.session_state["emails_df"].iloc[selected_index] = selected_email

            # Init 'edited_response' (Streamlit Weadget) (!!! IMPORTANT !!!)
            if "edited_response" in st.session_state:
                del st.session_state["edited_response"]
                
            st.rerun()
    elif "is_review_later" in st.session_state and st.session_state["is_review_later"] is True:
        if selected_email is None:
            # Display an INFO MESSAGE
            info_pop_up("Aucun message n'est selectionné")
        else:
            # Update the response and the feedback
            selected_email["response"] = st.session_state.get("edited_response", "")
            selected_email["is_ok"] = st.session_state.get("feedback", None)
            selected_email["is_reviewed_later"] = True

            selected_uid = selected_email["uid"]

            # Add the email to 'review_later_emails_df'
            st.session_state["review_later_emails_df"] = pd.concat(
                [st.session_state["review_later_emails_df"], pd.DataFrame([selected_email])],
                ignore_index=True
            )

            # Remove the email from 'emails_df' using the 'uid'
            st.session_state["emails_df"] = st.session_state["emails_df"][st.session_state["emails_df"]["uid"] != selected_uid]

            # Prepare values to update in the database
            values = {
                "uid": selected_uid,
                "response": selected_email["response"],
                "is_ok": selected_email["is_ok"],
                "is_reviewed_later": True
            }
            # Update the database
            postgres.update_row(DB_SCHEMA, response_table, values=values)

            st.rerun()

    elif "is_process" in st.session_state and st.session_state["is_process"] is True:
        if selected_email is None:
            # Display an INFO MESSAGE
            info_pop_up("Aucun message n'est sélectionné")
        else:
            if st.session_state.get("feedback", None) is None:
            # Display an INFO MESSAGE
                info_pop_up("Veuillez laisser l'évaluation à la réponse d'IA")
            else:
                source_df_name = "emails_df"  # Valeur par défaut

                if chosen_tab == '2':
                    source_df_name = "review_later_emails_df"

                # Update the response and the feedback
                selected_email["response"] = st.session_state.get("edited_response", "")
                selected_email["is_ok"] = st.session_state.get("feedback", None)

                selected_uid = selected_email["uid"]

                # Add the email to 'processed_emails_df'
                st.session_state["processed_emails_df"] = pd.concat(
                    [st.session_state["processed_emails_df"], pd.DataFrame([selected_email])],
                    ignore_index=True
                )

                # Remove the email from the source DataFrame using the 'uid'
                st.session_state[source_df_name] = st.session_state[source_df_name][st.session_state[source_df_name]["uid"] != selected_uid]

                # ################### #
                #  REPLY TO AN EMAIL  # 
                # ################### #
                with info_col:
                    with st.spinner("Envoie de la réponse ..."):
                        email_account.reply(uid=selected_email.get("uid"),
                                            message_id=selected_email.get("message_id"),
                                            in_reply_to=selected_email.get("in_reply_to"),
                                            references=selected_email.get("references"),
                                            #reference = selected_email.get('reference_offer'),
                                            #attachment_mail = selected_email.get('attachment_mail'),
                                            # to_addrs=[RECIPIENT_EMAIL_USERNAME], #TODO: change with to_addrs=[selected_email.get('from_addr')]
                                            to_addrs=[selected_email.get('from_addr')], # TO REPLACE: !!!!!!!!! [RECIPIENT_EMAIL_USERNAME]   !!!!!!!!!
                                            subject=f'Re: {selected_email.get("subject")}' if selected_email.get("subject") is not None else 'Re:', 
                                            content=selected_email.get("response"),
                                            attachments=uploaded_files)
                                            
                # PREPARE VALUES to UPDATE in DB            
                values = {
                            "uid": selected_email["uid"],
                            "response": selected_email["response"],
                            "is_ok": selected_email["is_ok"],
                            "send_date": datetime.now(tz=CET), # set up the current datetime (!!! IMPORTANT !!!)
                }
                # UPDATE VALUES in DB
                postgres.update_row(DB_SCHEMA, response_table, values=values)

                st.rerun()
    elif "is_remove_validated" in st.session_state and st.session_state["is_remove_validated"] is True:
        if selected_email is not None:
            source_df_name = "emails_df"  # Default value

            if chosen_tab == '2':
                source_df_name = "review_later_emails_df"

            # Update the response and the feedback
            selected_email["response"] = st.session_state.get("edited_response", "")
            selected_email["is_ok"] = st.session_state.get("feedback", None)

            selected_uid = selected_email["uid"]

            # Add the email to 'removed_emails_df'
            st.session_state["removed_emails_df"] = pd.concat(
                [st.session_state["removed_emails_df"], pd.DataFrame([selected_email])],
                ignore_index=True
            )
            # Remove the email from the source DataFrame using the 'uid'
            st.session_state[source_df_name] = st.session_state[source_df_name][st.session_state[source_df_name]["uid"] != selected_uid]

            # ################# #
            #  REMOVE AN EMAIL  # 
            # ################# #
            with info_col:
                with st.spinner("Changement du status du message à la boite émail ..."):
                    email_account.delete(uid=selected_email.get("uid"))

            # PREPARE VALUES to UPDATE in DB
            values = {
                        "uid": selected_email["uid"],
                        "response": selected_email["response"],
                        "is_ok": selected_email["is_ok"],
                        "delete_date": datetime.now(tz=CET), # set up the current datetime (!!! IMPORTANT !!!)
                    } 
            # UPDATE VALUES in DB
            postgres.update_row(DB_SCHEMA, response_table, values=values)
                    
            st.rerun()

    elif "is_restore" in st.session_state and st.session_state["is_restore"] is True:
        if selected_email is None:
            # Display an INFO MESSAGE
            info_pop_up("Aucun message n'est selectionné")
        else:
            source_df = "emails_df" # a default value

            if selected_email["is_reviewed_later"] is True:
                source_df = "review_later_emails_df"

            # Convert pd.Series --> pd.DataFrame
            selected_email_df = pd.DataFrame([selected_email], index=[selected_email.name])
                
            # Add back a 'selected_email_df' to 'source_df'
            source_emails_df = st.session_state[source_df]
            source_emails_df = pd.concat([source_emails_df, selected_email_df], axis='index')
            # source_emails_df = source_emails_df.sort_values(by='date', ascending=True if source_df != 'processed_emails_df' else False).reset_index(drop=True)
            st.session_state[source_df] = source_emails_df

            # Delete a 'selected_email_df' from 'removed_emails_df'
            st.session_state["removed_emails_df"].drop(index=selected_email_df.index, inplace=True)
            # st.session_state["removed_emails_df"] = st.session_state["removed_emails_df"].reset_index(drop=True)

            # Clean up a memory
            del source_df, source_emails_df, selected_email_df

            # ################## #
            #  RESTORE AN EMAIL  #  <-- TO DO: add a function email_account.restore()
            # ################## #
            # with info_col:
            #    with st.spinner("Changement du status du message à la boite émail ..."):
            #        email_account.restore(uid=selected_email.get("uid")) 

            # PREPARE VALUES to UPDATE in DB
            values = {
                        "uid": selected_email["uid"],
                        "delete_date": None, # init the value (!!! IMPORTANT !!!)
                    } 
            # UPDATE VALUES in DB
            postgres.update_row(DB_SCHEMA, response_table, values=values)
            del st.session_state["emails_df"]
            del st.session_state["review_later_emails_df"]
            del st.session_state["removed_emails_df"]
            
            st.rerun()

    elif "is_logout" in st.session_state and st.session_state["is_logout"]:
        st.rerun()                


if __name__ == '__main__':
    main()