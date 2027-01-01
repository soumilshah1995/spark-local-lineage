#!/usr/bin/env bash
# Local Spark -> Amazon S3 Tables, with AWS Glue Data Lineage and Data Quality.
#
# Usage:
#   export TABLE_BUCKET_ARN=arn:aws:s3tables:<region>:<account-id>:bucket/<table-bucket>
#   export AWS_PROFILE=<your-profile>    # optional
#   ./run.sh                             # all checks should pass
#   BAD_ROW=1 ./run.sh                   # adds a bad order; checks fail, aggregate is not rebuilt

set -euo pipefail

: "${TABLE_BUCKET_ARN:?Set TABLE_BUCKET_ARN to your S3 table bucket ARN}"

# arn:aws:s3tables:<region>:<account-id>:bucket/<name>
IFS=: read -r _ _ _ REGION ACCOUNT_ID _ <<< "$TABLE_BUCKET_ARN"
export AWS_REGION="$REGION"
export AWS_DEFAULT_REGION="$REGION"
export SPARK_LOCAL_IP=127.0.0.1

export ACCOUNT_ID
export TABLE_BUCKET="${TABLE_BUCKET_ARN##*/}"
export NAMESPACE="${NAMESPACE:-lab1_validation}"

ROOT="$(cd "$(dirname "$0")" && pwd)"
SDK_JAR="${ROOT}/jars/bundle-2.55.8.jar"
LINEAGE_JAR="${ROOT}/jars/GlueOpenLineageSpark-1.0.jar"
DQ_JAR="${ROOT}/jars/dq-core-2.1.0.jar"

for jar in "$SDK_JAR" "$LINEAGE_JAR" "$DQ_JAR"; do
  [[ -f "$jar" ]] || { echo "Missing $jar. Run: python3 download_jars.py" >&2; exit 1; }
done

PACKAGES="org.apache.iceberg:iceberg-spark-runtime-4.0_2.13:1.11.0"
PACKAGES+=",software.amazon.s3tables:s3-tables-catalog-for-iceberg-runtime:0.1.8"

# The SDK bundle must come BEFORE the lineage JAR, which contains conflicting copies
# of some AWS SDK classes.
# spark.emr.*: the Data Quality library only runs on AWS platforms, so these settings
# present your machine as EMR on EC2.
exec spark-submit \
  --name local_customer_orders \
  --packages "$PACKAGES" \
  --jars "${SDK_JAR},${LINEAGE_JAR},${DQ_JAR}" \
  --conf spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions \
  --conf spark.sql.defaultCatalog=s3tables \
  --conf spark.sql.catalog.s3tables=org.apache.iceberg.spark.SparkCatalog \
  --conf spark.sql.catalog.s3tables.catalog-impl=software.amazon.s3tables.iceberg.S3TablesCatalog \
  --conf "spark.sql.catalog.s3tables.warehouse=${TABLE_BUCKET_ARN}" \
  --conf "spark.sql.catalog.s3tables.client.region=${REGION}" \
  --conf spark.extraListeners=io.openlineage.spark.agent.OpenLineageSparkListener \
  --conf spark.openlineage.transport.type=amazon_glue_api \
  --conf spark.openlineage.transport.region="${REGION}" \
  --conf spark.openlineage.namespace=spark-local \
  --conf spark.openlineage.columnLineage.datasetLineageEnabled=true \
  --conf spark.glue.accountId="${ACCOUNT_ID}" \
  --conf spark.emr.clusterId=j-LOCALDQTEST \
  --conf spark.emr.stepId=s-LOCALDQTEST \
  --conf spark.ui.enabled=false \
  "${ROOT}/job.py"
