#!/usr/bin/env bash
# ------------------------------------------------------------
#  dump_sqlite_schema.sh
#  Produces an HTML file that contains the full schema of all
#  tables in a given SQLite database.
# ------------------------------------------------------------

# ---- Configuration ------------------------------------------------
# Path to the SQLite database (change it to your own location)
DB_PATH="${1:-./DATABASE/DB/nisers.db}"   # you can also pass it as the 1st argument

# Output file (HTML)
OUT_FILE="${2:-sqlite_schema.html}"      # you can also pass it as the 2nd argument

# Temporary file that will hold the raw .schema output
TMP_SCHEMA=$(mktemp)

# ---- Helper functions ---------------------------------------------
html_header() {
cat <<EOF
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>SQLite Schema – $(basename "$DB_PATH")</title>
    <style>
        body { font-family: sans-serif; margin: 2rem; background:#f9f9f9; }
        h1   { color:#2c3e50; }
        h2   { color:#34495e; margin-top:2rem; }
        pre  { background:#fff; border:1px solid #ddd; padding:1rem;
               overflow:auto; white-space:pre-wrap; word-wrap:break-word; }
    </style>
</head>
<body>
<h1>Database schema for <code>$(basename "$DB_PATH")</code></h1>
EOF
}

html_footer() {
cat <<EOF
</body>
</html>
EOF
}

# ---- Main ---------------------------------------------------------
# 1. Get the list of tables
tables=$(sqlite3 "$DB_PATH" ".tables")
if [[ -z $tables ]]; then
    echo "   No tables found (or cannot open DB at '$DB_PATH')."
    exit 1
fi

# 2. Dump the schema of every table into a temporary file
: > "$TMP_SCHEMA"
for tbl in $tables; do
    echo "-- Schema for table: $tbl" >> "$TMP_SCHEMA"
    sqlite3 "$DB_PATH" ".schema $tbl" >> "$TMP_SCHEMA"
    echo -e "\n" >> "$TMP_SCHEMA"
done

# 3. Build the HTML file
{
    html_header
    # Write each table as a separate section
    while IFS= read -r line; do
        if [[ $line == "-- Schema for table:"* ]]; then
            tbl_name=${line#-- Schema for table: }
            echo "<h2>Table: <code>${tbl_name}</code></h2>"
            echo "<pre>"
        elif [[ -z $line ]]; then
            echo "</pre>"
        else
            # Escape HTML special characters
            esc=$(printf '%s' "$line" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g')
            echo "$esc"
        fi
    done < "$TMP_SCHEMA"
    html_footer
} > "$OUT_FILE"

# 4. Clean up
rm -f "$TMP_SCHEMA"

echo "   Schema written to $(realpath "$OUT_FILE")"
echo "   Open it in a browser to browse the full schema."
