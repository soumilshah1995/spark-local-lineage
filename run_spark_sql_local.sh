#!/usr/bin/env bash
# Local Spark SQL -> Amazon S3 Tables, with lineage sent to the AWS Glue Data Catalog.
#
# Usage:
#   export TABLE_BUCKET_ARN=arn:aws:s3tables:<region>:<account-id>:bucket/<table-bucket>
#   export AWS_PROFILE=<your-profile>                   # optional
#   ./run_spark_sql_local.sh -f create_tables_spark.sql
#   ./run_spark_sql_local.sh                            # interactive

set -euo pipefail

: "${TABLE_BUCKET_ARN:?Set TABLE_BUCKET_ARN to your S3 table bucket ARN}"

# arn:aws:s3tables:<region>:<account-id>:bucket/<name>
IFS=: read -r _ _ _ REGION ACCOUNT_ID _ <<< "$TABLE_BUCKET_ARN"
export AWS_REGION="$REGION"
export AWS_DEFAULT_REGION="$REGION"
export SPARK_LOCAL_IP=127.0.0.1

ROOT="$(cd "$(dirname "$0")" && pwd)"
CATALOG=s3tables
SDK_JAR="${ROOT}/jars/bundle-2.55.8.jar"
LINEAGE_JAR="${ROOT}/jars/GlueOpenLineageSpark-1.0.jar"

for jar in "$SDK_JAR" "$LINEAGE_JAR"; do
  [[ -f "$jar" ]] || { echo "Missing $jar. Run: python3 download_jars.py" >&2; exit 1; }
done

PACKAGES="org.apache.iceberg:iceberg-spark-runtime-4.0_2.13:1.11.0"
PACKAGES+=",software.amazon.s3tables:s3-tables-catalog-for-iceberg-runtime:0.1.8"

aws sts get-caller-identity >/dev/null && echo "AWS credentials OK"

# The SDK bundle must come BEFORE the lineage JAR, which contains conflicting copies
# of some AWS SDK classes. In the other order, CREATE TABLE fails with NoSuchMethodError.
exec spark-sql \
  --name local_customer_orders \
  --packages "$PACKAGES" \
  --jars "${SDK_JAR},${LINEAGE_JAR}" \
  --conf spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions \
  --conf spark.sql.defaultCatalog="${CATALOG}" \
  --conf "spark.sql.catalog.${CATALOG}=org.apache.iceberg.spark.SparkCatalog" \
  --conf "spark.sql.catalog.${CATALOG}.catalog-impl=software.amazon.s3tables.iceberg.S3TablesCatalog" \
  --conf "spark.sql.catalog.${CATALOG}.warehouse=${TABLE_BUCKET_ARN}" \
  --conf "spark.sql.catalog.${CATALOG}.client.region=${REGION}" \
  --conf spark.extraListeners=io.openlineage.spark.agent.OpenLineageSparkListener \
  --conf spark.openlineage.transport.type=amazon_glue_api \
  --conf spark.openlineage.transport.region="${REGION}" \
  --conf spark.openlineage.namespace=spark-local \
  --conf spark.openlineage.columnLineage.datasetLineageEnabled=true \
  --conf spark.glue.accountId="${ACCOUNT_ID}" \
  "$@"
