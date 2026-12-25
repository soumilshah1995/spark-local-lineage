-- Lab1: bronze customers + orders → silver customer_orders_summary
-- Run: ./run_spark_sql_local.sh -f create_tables_spark.sql

CREATE NAMESPACE IF NOT EXISTS test;

-- Bronze: customers
CREATE TABLE IF NOT EXISTS test.customers (
  customer_id  int,
  region       string,
  signup_date  date
)
USING iceberg;

-- Bronze: orders
CREATE TABLE IF NOT EXISTS test.orders (
  order_id     int,
  customer_id  int,
  order_date   date,
  amount       double
)
USING iceberg
PARTITIONED BY (months(order_date));

-- Silver: join + aggregate
CREATE TABLE IF NOT EXISTS test.customer_orders_summary (
  region            string,
  order_month       date,
  order_count       bigint,
  total_amount      double,
  avg_order_amount  double
)
USING iceberg
PARTITIONED BY (months(order_month));

INSERT INTO test.customers VALUES
  (10, 'east', DATE '2023-01-10'),
  (11, 'west', DATE '2023-03-15'),
  (12, 'east', DATE '2023-06-01');

INSERT INTO test.orders VALUES
  (1, 10, DATE '2024-01-15', 25.0),
  (2, 11, DATE '2024-01-16', 40.0),
  (3, 10, DATE '2024-01-20', 15.0),
  (4, 12, DATE '2024-02-01', 60.0),
  (5, 11, DATE '2024-02-03', 30.0),
  (6, 10, DATE '2024-02-05', 45.0);

-- Lineage edge: customers + orders → customer_orders_summary
INSERT INTO test.customer_orders_summary
SELECT
  c.region,
  CAST(date_trunc('MONTH', o.order_date) AS date) AS order_month,
  COUNT(*)                                        AS order_count,
  SUM(o.amount)                                   AS total_amount,
  AVG(o.amount)                                   AS avg_order_amount
FROM test.orders o
JOIN test.customers c ON o.customer_id = c.customer_id
GROUP BY
  c.region,
  CAST(date_trunc('MONTH', o.order_date) AS date);

SHOW TABLES IN test;
SELECT * FROM test.customer_orders_summary ORDER BY order_month, region;
