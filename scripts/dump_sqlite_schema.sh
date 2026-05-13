#!/usr/bin/env bash
# ------------------------------------------------------------
#  dump_sqlite_schema.sh
#  Produces an HTML file that contains the full schema of all
#  tables in a given SQLite database.
# ------------------------------------------------------------

# ---- Configuration ------------------------------------------------
DB_PATH="${1:-./DATABASE/DB/nisers.db}"
OUT_FILE="${2:-sqlite_schema.html}"
OUT_FILE_TXT="${OUT_FILE%.html}.txt"
TMP_SCHEMA=$(mktemp)

# ---- Helper functions ---------------------------------------------
html_header() {
    cat <<'EOF'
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
    cat <<'EOF'
</body>
</html>
EOF
}

# ---- Main ---------------------------------------------------------
tables=$(sqlite3 "$DB_PATH" ".tables")
if [[ -z $tables ]]; then
    echo "   No tables found (or cannot open DB at '$DB_PATH')."
    exit 1
fi

: >"$TMP_SCHEMA"
for tbl in $tables; do
    echo "-- Schema for table: $tbl" >>"$TMP_SCHEMA"
    sqlite3 "$DB_PATH" ".schema $tbl" >>"$TMP_SCHEMA"
    echo "" >>"$TMP_SCHEMA" # one *single* newline – no need for -e "\n"
done

{
    html_header

    # -------------------------------------------------
    # NEW: state‑machine that closes <pre> only when a new table starts
    # -------------------------------------------------
    in_pre=0
    while IFS= read -r line; do
        if [[ $line == "-- Schema for table:"* ]]; then
            # close previous <pre> if we were inside one
            if ((in_pre)); then
                echo "</pre>"
                in_pre=0
            fi
            tbl_name=${line#-- Schema for table: }
            echo "<h2>Table: <code>${tbl_name}</code></h2>"
            echo "<pre>"
            in_pre=1
        else
            # Escape HTML entities
            esc=$(printf '%s' "$line" |
                sed -e 's/&/\&amp;/g' \
                    -e 's/</\&lt;/g' \
                    -e 's/>/\&gt;/g')
            printf '%s\n' "$esc"
        fi
    done <"$TMP_SCHEMA"

    # Close the very last <pre> (if any)
    if ((in_pre)); then
        echo "</pre>"
    fi

    html_footer
} >"$OUT_FILE"

rm -f "$TMP_SCHEMA"

sqlite3 "$DB_PATH" ".schema" >"$OUT_FILE_TXT"
echo "   Txt Schema written to $(realpath "$OUT_FILE_TXT")"
echo
echo "   Schema written to $(realpath "$OUT_FILE")"
echo "   Open it in a browser to browse the full schema."
