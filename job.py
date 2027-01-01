"""Two Iceberg tables -> one aggregate table on S3 Tables, with data quality checks.

Run with ./run.sh. Data Quality is called straight from jars/dq-core-2.1.0.jar,
so no awsdataquality Python package is needed.
"""
import json
import os
import sys

from pyspark.sql import DataFrame, SparkSession

ACCOUNT_ID = os.environ["ACCOUNT_ID"]
TABLE_BUCKET = os.environ["TABLE_BUCKET"]
NAMESPACE = os.environ["NAMESPACE"]


def check(spark, table, rules):
    """Run DQDL rules on a table, publish the results to Glue, return True if all pass."""
    jvm = spark._jvm
    publishing = {
        "dataQualityEvaluationContext": f"lab1_{table}",
        "enableDataQualityResultsPublishing": "true",
        "publishToDataCatalogTarget": {
            "CatalogId": f"{ACCOUNT_ID}:s3tablescatalog/{TABLE_BUCKET}",
            "DatabaseName": NAMESPACE,
            "TableName": table,
        },
    }
    java_results = jvm.software.amazon.dataquality.EvaluateDataQuality.apply(
        spark.table(f"{NAMESPACE}.{table}")._jdf,
        f"Rules = [ {', '.join(rules)} ]",
        json.dumps(publishing),
        "{}",                               # no extra options
        jvm.PythonUtils.toScalaMap({}),     # no reference datasets
    )
    rows = DataFrame(java_results, spark).select("Rule", "Outcome", "FailureReason").collect()

    print(f"\n=== Data quality: {table} ===")
    for row in rows:
        print(f"  {row.Outcome:<7} {row.Rule}  {row.FailureReason or ''}")
    return bool(rows) and all(row.Outcome == "Passed" for row in rows)


def main():
    spark = SparkSession.builder.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    spark.sql(f"CREATE NAMESPACE IF NOT EXISTS {NAMESPACE}")
    spark.sql(f"CREATE TABLE IF NOT EXISTS {NAMESPACE}.customers (customer_id INT, region STRING) USING iceberg")
    spark.sql(f"CREATE TABLE IF NOT EXISTS {NAMESPACE}.orders (order_id INT, customer_id INT, amount DOUBLE) USING iceberg")
    spark.sql(f"CREATE TABLE IF NOT EXISTS {NAMESPACE}.customer_orders_summary (region STRING, order_count BIGINT, total_amount DOUBLE) USING iceberg")

    # INSERT OVERWRITE keeps reruns from duplicating rows.
    spark.sql(f"INSERT OVERWRITE {NAMESPACE}.customers VALUES (10, 'east'), (11, 'west'), (12, 'east')")
    orders = "(1, 10, 25.0), (2, 11, 40.0), (3, 10, 15.0), (4, 12, 60.0)"
    if os.environ.get("BAD_ROW") == "1":
        orders += ", (CAST(NULL AS INT), 10, -5.0)"
    spark.sql(f"INSERT OVERWRITE {NAMESPACE}.orders VALUES {orders}")

    # Check the inputs first; only build the aggregate from good data.
    inputs_ok = all([
        check(spark, "customers", ["RowCount > 0", 'IsComplete "customer_id"', 'IsUnique "customer_id"', 'IsComplete "region"']),
        check(spark, "orders", ["RowCount > 0", 'IsComplete "order_id"', 'IsUnique "order_id"', 'ColumnValues "amount" > 0']),
    ])
    if not inputs_ok:
        print("\nFAILED: input checks did not pass; aggregate not rebuilt.")
        sys.exit(1)

    spark.sql(f"""
        INSERT OVERWRITE {NAMESPACE}.customer_orders_summary
        SELECT c.region, COUNT(*), SUM(o.amount)
        FROM {NAMESPACE}.orders o
        JOIN {NAMESPACE}.customers c ON o.customer_id = c.customer_id
        GROUP BY c.region
    """)
    spark.table(f"{NAMESPACE}.customer_orders_summary").orderBy("region").show()

    if not check(spark, "customer_orders_summary", ["RowCount > 0", 'IsComplete "region"', 'ColumnValues "total_amount" > 0']):
        print("\nFAILED: aggregate checks did not pass.")
        sys.exit(1)

    print("\nPASSED: tables written and all data quality checks passed.")
    spark.stop()


if __name__ == "__main__":
    main()
