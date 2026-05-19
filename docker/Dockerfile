FROM python:3.11-slim

## Change timezone
ENV CONTAINER_TIMEZONE Europe/Paris
ENV TZ Europe/Paris

WORKDIR /usr/src/streamlit_app

## Add packages dependencies to WORKDIR
COPY ./requirements.txt .

## Install packages dependencies and dos2unix
RUN apt-get update && \
    apt-get -y install libpq-dev gcc locales cron rsyslog dos2unix && \
    sed -i -e 's/# fr_FR.UTF-8 UTF-8/fr_FR.UTF-8 UTF-8/' /etc/locale.gen && \
    dpkg-reconfigure --frontend=noninteractive locales && \
    pip install -r requirements.txt --no-cache-dir && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# Set local settings
ENV LC_ALL fr_FR.UTF-8

# Add ALL to WORKDIR
COPY . .

# Convert Windows line endings to Unix line endings for shell scripts
RUN dos2unix ./app/cron/start_cron.sh && \
    dos2unix ./app/cron/execute_cron.sh

# Change mode to "executable"
RUN chmod +x ./app/cron/start_cron.sh && \
    chmod +x ./app/cron/execute_cron.sh

# Copy a local file 'crontab_script' at the required folder (!!!) 
COPY ./app/cron/crontab_script /etc/cron.d/crontab_script

# Set the required permissions (!!!) and add the cron file to 'crontab'  
RUN chmod 0644 /etc/cron.d/crontab_script && \
    /usr/bin/crontab /etc/cron.d/crontab_script

EXPOSE 8501 

ENTRYPOINT ["/bin/bash", "-c", "./app/cron/start_cron.sh;streamlit run ./app/streamlit_app.py --server.port=8501 --server.address=0.0.0.0"]