#!/bin/bash

# Retrieve the Docker environnement variables
scriptPath=$(dirname "$(readlink -f "$0")")

# Save the Docker environnement variables as a file
printenv | sed 's/^\(.*\)$/export \1/g' > ${scriptPath}/.docker_env.sh

# Change mode to 'executable' 
chmod +x ${scriptPath}/.docker_env.sh

# Start a cron command (in a daemon mode)
cron