#!/usr/bin/env bash
# Delete namespaces, and every table in them, from your S3 table bucket.
# This cannot be undone. It lists what it found and asks before deleting.
#
# Usage:
#   export TABLE_BUCKET_ARN=arn:aws:s3tables:<region>:<account-id>:bucket/<table-bucket>
#   export AWS_PROFILE=<your-profile>    # optional
#   ./clean_up.sh                        # lab1_validation (what run.sh creates)
#   ./clean_up.sh test other_ns          # specific namespaces
#   ./clean_up.sh -y                     # skip the question

set -euo pipefail

: "${TABLE_BUCKET_ARN:?Set TABLE_BUCKET_ARN to your S3 table bucket ARN}"

IFS=: read -r _ _ _ REGION _ <<< "$TABLE_BUCKET_ARN"
export AWS_REGION="$REGION"
export AWS_DEFAULT_REGION="$REGION"

assume_yes=0
if [[ "${1:-}" == "-y" ]]; then
  assume_yes=1
  shift
fi
[[ $# -gt 0 ]] || set -- lab1_validation

tables_in() {
  aws s3tables list-tables --table-bucket-arn "$TABLE_BUCKET_ARN" --namespace "$1" \
    --query 'tables[].name' --output text
}

existing=$(aws s3tables list-namespaces --table-bucket-arn "$TABLE_BUCKET_ARN" \
  --query 'namespaces[].namespace[0]' --output text | tr '\t' '\n')

found=()
echo "Bucket: $TABLE_BUCKET_ARN"
for ns in "$@"; do
  if ! grep -qxF -- "$ns" <<<"$existing"; then
    echo "$ns: not found, skipping"
    continue
  fi
  found+=("$ns")
  tables=$(tables_in "$ns")
  echo "$ns:"
  for table in $tables; do
    echo "  $table"
  done
done

if [[ ${#found[@]} -eq 0 ]]; then
  echo "Nothing to delete."
  exit 0
fi

if [[ $assume_yes -eq 0 ]]; then
  read -r -p "Delete the above? [y/N] " answer || answer=""
  if [[ "$answer" != [yY] ]]; then
    echo "Cancelled. Nothing was deleted."
    exit 0
  fi
fi

for ns in "${found[@]}"; do
  tables=$(tables_in "$ns")
  for table in $tables; do
    aws s3tables delete-table --table-bucket-arn "$TABLE_BUCKET_ARN" --namespace "$ns" --name "$table"
    echo "deleted table $ns.$table"
  done
  aws s3tables delete-namespace --table-bucket-arn "$TABLE_BUCKET_ARN" --namespace "$ns"
  echo "deleted namespace $ns"
done
