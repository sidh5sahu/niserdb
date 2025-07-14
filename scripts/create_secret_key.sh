basePath=$(git rev-parse --show-toplevel)
python3 -c "import secrets; print(secrets.token_hex(32))" > ${basePath}/.secret_key