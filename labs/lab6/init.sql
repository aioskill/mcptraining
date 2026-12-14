CREATE DATABASE mcp_inventory;
USE mcp_inventory;

CREATE TABLE applications (
    app_id VARCHAR(12) PRIMARY KEY,
    name VARCHAR(80) NOT NULL,
    owner_team VARCHAR(40) NOT NULL,
    status VARCHAR(20) NOT NULL,
    annual_cost DECIMAL(10, 2) NOT NULL
);

CREATE TABLE findings (
    finding_id INT PRIMARY KEY,
    app_id VARCHAR(12) NOT NULL,
    severity VARCHAR(12) NOT NULL,
    state VARCHAR(12) NOT NULL,
    FOREIGN KEY (app_id) REFERENCES applications(app_id)
);

INSERT INTO applications VALUES
    ('APP-100', 'Claims Portal', 'Insurance', 'in_review', 12000.00),
    ('APP-200', 'Billing Gateway', 'Finance', 'approved', 28000.00),
    ('APP-300', 'Policy Archive', 'Insurance', 'draft', 6500.00),
    ('APP-400', 'Vendor Register', 'Finance', 'in_review', 9500.00);

INSERT INTO findings VALUES
    (1, 'APP-100', 'high', 'open'),
    (2, 'APP-100', 'medium', 'closed'),
    (3, 'APP-200', 'low', 'closed'),
    (4, 'APP-400', 'high', 'open');

CREATE USER 'mcp_reader'@'%' IDENTIFIED BY 'workshop-read-only';
GRANT SELECT ON mcp_inventory.applications TO 'mcp_reader'@'%';
GRANT SELECT ON mcp_inventory.findings TO 'mcp_reader'@'%';
