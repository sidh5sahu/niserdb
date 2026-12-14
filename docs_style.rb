# mdl style for this repository's docs.
# Docs use long lines (tables, code references) and ordered lists with
# real incrementing numbers. Otherwise all default rules apply.
all
exclude_rule 'MD013' # Line length
rule 'MD029', :style => 'ordered' # Ordered list item prefix
