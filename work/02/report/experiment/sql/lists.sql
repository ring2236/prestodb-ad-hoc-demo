-- PostgreSQL 16. Run once in a new test database after seed.sql.
-- The first 10,000 IDs have the same group in both lists. One row per key.
CREATE TABLE groups_500k (custkey bigint PRIMARY KEY, customer_group varchar(20) NOT NULL);
INSERT INTO groups_500k
 SELECT k, CASE WHEN k % 5 < 3 THEN 'retail' ELSE 'enterprise' END
 FROM generate_series(1,500000) AS s(k);
CREATE TABLE groups_10k (LIKE groups_500k INCLUDING ALL);
INSERT INTO groups_10k SELECT * FROM groups_500k WHERE custkey <= 10000;
ANALYZE groups_500k;
ANALYZE groups_10k;
