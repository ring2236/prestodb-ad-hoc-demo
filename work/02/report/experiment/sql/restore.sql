UPDATE customer_groups SET customer_group = 'retail'
WHERE custkey = 1 AND customer_group = 'enterprise' RETURNING custkey, customer_group;
