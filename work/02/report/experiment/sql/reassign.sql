UPDATE customer_groups SET customer_group = 'enterprise'
WHERE custkey = 1 AND customer_group = 'retail' RETURNING custkey, customer_group;
