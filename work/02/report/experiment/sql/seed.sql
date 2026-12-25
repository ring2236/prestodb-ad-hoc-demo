CREATE TABLE customer_groups (
    custkey bigint PRIMARY KEY,
    customer_group varchar(20) NOT NULL
);

INSERT INTO customer_groups VALUES
    (1, 'retail'),
    (2, 'retail'),
    (4, 'enterprise');
