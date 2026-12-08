#!/usr/bin/env bash
set -eufo pipefail

# The console's power, through the iBoot. Its host comes from --host, or
# else from bench.env at the top of the repo (found from this script's own
# place, so it runs from anywhere).

state=""
silent=""
host=""

while [[ $# -gt 0 ]] ; do
  case $1 in
    -n|--state)
      state="$2"
      shift
      shift
      ;;
    -h|--host)
      host="$2"
      shift
      shift
      ;;
    -l|--silent)
      silent=true
      shift
      ;;
    -*|--*)
      echo "Unknown option $1"
      exit 1
      ;;
    *)
      echo "Syntax error at $1"
      exit 1
      ;;
  esac
done

if [[ -z $host ]] ; then
    bench="$(dirname "$0")/../bench.env"
    host=$(sed -n 's/^IBOOT_HOST=//p' "$bench" 2>/dev/null || true)
fi

if [[ -z $host ]] ; then
    if [[ -z $silent ]] ; then
        echo "No hostname given. Please give --host, or set IBOOT_HOST in bench.env."
        exit 1
    else
        exit 0
    fi
fi

if [[ -z $state ]] ; then
    echo "No state given. Please provide --state argument."
    exit 1
fi

curl -sS "http://${host}/?s=${state}" > /dev/null
