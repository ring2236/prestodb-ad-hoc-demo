-- Only on the disposable copy created for this test, after the unindexed probe.
CREATE INDEX orders02_cover ON orders_sf1 (orderkey) INCLUDE (custkey);
