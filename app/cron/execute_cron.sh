#!/bin/bash

# scriptPath=$(dirname "$(readlink -f "$0")")
# source "${scriptPath}/.env.sh"

export WORKDIR=/usr/src/streamlit_app
cd $WORKDIR

# Execute .sh to setup a Docker environnement variables
source $WORKDIR/app/cron/.docker_env.sh

# ########################################################## #
#    TESTS: the Docker variables should be available here    #
# ########################################################## #
# 
# echo date
# echo "Hello from a cron command" 
# echo "LOGLEVEL = ${LOGLEVEL}"
# echo "POSTGRES_PORT = ${POSTGRES_PORT}"

# Execute a Python script (!!! IMPORTANT !!! we need to specify the ABSOLUTE PYTHON PATH) 
/usr/local/bin/python3 $WORKDIR/app/check_newmails.py