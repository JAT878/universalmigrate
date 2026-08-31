> **Note:** This document is the broad, all-connector product vision. For the
> focused, buildable architecture and phased plan scoped to **relational→relational**
> migrations (PostgreSQL ↔ SQL Server ↔ MySQL), including the M&A "merge two
> different databases" case, see [`architecture-relational.md`](./architecture-relational.md).

1. Product Definition
Build UniversalMigrate, a lightweight, secure, cloud-based migration platform for rapidly moving schemas and data between heterogeneous systems.

UniversalMigrate is designed for:

Data migration consultants
Data engineers
Application engineers
Implementation teams
Short-term migration projects
Lift-and-shift workloads
The core product philosophy is:

Connect → Discover → Map → Validate → Test → Migrate → Verify → Destroy

UniversalMigrate must be significantly simpler and faster to operate than a traditional enterprise ETL/data integration platform.

It should not become a permanent copy of the customer's data.

The control plane stores metadata and configuration, while actual customer data should flow primarily through temporary, isolated execution environments:

SOURCE
   ↓
EPHEMERAL EXECUTION WORKER
   ├── Extract
   ├── Transform
   ├── Validate
   └── Load
   ↓
DESTINATION

When the migration is complete, the execution environment can be destroyed.

2. Core Product Goals
The platform must optimize for:

Lightweight
Minimal infrastructure
Fast project creation
No permanent migration servers
No unnecessary data persistence
Disposable execution environments
Small operational footprint
Fast
A consultant should be able to go from:

New Project
    ↓
Connect Source
    ↓
Connect Destination
    ↓
Discover Schema
    ↓
Auto Map
    ↓
Validate
    ↓
Run

in minutes.

Secure
Security is a core product feature.

Implement:

Tenant isolation
Encryption
Secret management
RBAC
Ephemeral workers
Network isolation
Controlled egress
Static egress IP support
Audit logging
Automatic project expiration
Least-privilege access
Secure credential handling
Intelligent
The platform should automatically understand:

Data types
Constraints
Relationships
Accepted values
Field lengths
Precision
Nullability
Primary keys
Foreign keys
Unique constraints
ORM/application models
Transformation requirements
The goal is to minimize manual migration configuration.

3. Supported Systems
Design the platform around an extensible Universal Connector Framework.

Initial connectors:

Relational
PostgreSQL
MySQL
SQL Server
Oracle
NoSQL
MongoDB
Cassandra
CRM
Salesforce
Cloud Warehouses
Snowflake
BigQuery
Do not fake support.

Every connector must explicitly expose its implementation status:

SUPPORTED
BETA
PLANNED

The architecture must allow new connectors to be added without rewriting the migration engine.

4. High-Level Architecture
Use four primary components.

                    ┌─────────────────────┐
                    │    Web Application  │
                    └──────────┬──────────┘
                               │
                         CONTROL PLANE
                               │
              ┌────────────────┼────────────────┐
              │                │                │
           Projects          Schemas         Templates
           Users             Mappings         Policies
           Jobs              Models           Audit
              │                │
              └────────────────┼────────────────┘
                               │
                         MIGRATION JOB
                               │
                    ┌──────────▼──────────┐
                    │ Ephemeral Worker    │
                    │                     │
                    │ Extract             │
                    │ Transform           │
                    │ Validate            │
                    │ Load                │
                    │ Verify              │
                    └──────────┬──────────┘
                               │
                 ┌─────────────┼─────────────┐
                 ↓             ↓             ↓
              SOURCE       UNIVERSAL      DESTINATION
             CONNECTOR        MODEL         CONNECTOR

Control Plane
Responsible for:

Authentication
Authorization
Organizations
Projects
Connector configuration
Credential references
Schema metadata
Universal models
Field mappings
Transformations
Migration plans
Job orchestration
Templates
Audit logs
Project lifecycle
The control plane should not handle bulk customer data unless explicitly required.

Execution Plane
Responsible for:

Connecting to source
Reading data
Applying transformations
Validating records
Writing destination data
Checkpointing
Verification
Reporting
Execution environments are temporary and disposable.

Connector Registry
Provides standardized interfaces for every source and destination.

Security Layer
Handles:

Credentials
Secrets
Encryption
Network policies
IP allowlists
Egress
Tenant isolation
RBAC
Audit logging
5. Recommended Technology Stack
Use this stack unless there is a strong technical reason to substitute equivalent technology.

Frontend
Next.js
React
TypeScript
Tailwind CSS
shadcn/ui
TanStack Query
React Flow
Zod
Backend
Python
FastAPI
Pydantic
SQLAlchemy
Alembic
PostgreSQL
Workflow / Jobs
Prefer:

Temporal
Alternative MVP:

Celery + Redis
Migration jobs are long-running workflows and must support:

Retry
Resume
Cancellation
Checkpoints
Failure recovery
Progress reporting
Infrastructure
Target AWS initially.

Use:

ECS/Fargate or Kubernetes
RDS PostgreSQL
S3
Secrets Manager
KMS
VPC
Private subnets
Controlled egress
CloudWatch
OpenTelemetry
Keep the application cloud-provider portable.

6. Multi-Tenant Data Model
Core entities:

Organization
User
OrganizationMembership
Project
ProjectMember

Connector
Credential

Migration
MigrationSource
MigrationDestination

SchemaSnapshot
TableMetadata
ColumnMetadata
RelationshipMetadata

UniversalModel
ModelField
ModelConstraint

Mapping
RelationshipMapping
Transformation
ValueMapping

MigrationJob
MigrationTask
MigrationCheckpoint
MigrationError

VerificationResult
Template
AuditEvent
ExecutionEnvironment
IPAllowlist

Every customer-owned object must have an organization/tenant relationship.

Never trust tenant IDs supplied by the client.

Always derive tenant authorization server-side.

7. Project Lifecycle
Projects are temporary migration workspaces.

Lifecycle:

CREATED
   ↓
CONFIGURING
   ↓
VALIDATING
   ↓
READY
   ↓
RUNNING
   ↓
VERIFYING
   ↓
COMPLETED

Failure states:

VALIDATION_FAILED
MIGRATION_FAILED
VERIFICATION_FAILED
CANCELLED
EXPIRED
CLEANUP_FAILED

Projects must have configurable TTL.

Example:

Project created
    ↓
TTL = 7 days
    ↓
Migration complete
    ↓
Verification/report
    ↓
Project expires
    ↓
Credentials revoked
    ↓
Worker destroyed
    ↓
Temporary artifacts deleted

8. Authentication and RBAC
Support:

Email/password
Secure sessions
Password reset
Rate limiting
MFA-ready architecture
OAuth/OIDC-ready architecture
Roles:

OWNER
ADMIN
ENGINEER
VIEWER
AUDITOR

Permissions:

project:create
project:read
project:update
project:delete

connection:create
connection:read
connection:update
connection:delete
connection:test

schema:discover
mapping:create
mapping:update

migration:create
migration:execute
migration:cancel
migration:verify

audit:read

template:create
template:manage

Implement centralized authorization.

9. Credential Security
Never store plaintext passwords.

Never return credentials to the browser after creation.

Prefer:

AWS Secrets Manager
KMS encryption
Short-lived credentials
IAM authentication
OAuth tokens
Service accounts
Support future credential types:

Static credentials
Temporary credentials
IAM authentication
OAuth
Service accounts
SSH tunnels
Private networking

Workers should receive only the credentials required for their specific migration.

Credentials must never appear in:

Logs
Audit events
Exceptions
Traces
Browser responses
Job metadata
10. Universal Connector Framework
Every connector must implement a common abstraction.

Conceptually:

class Connector:

    validate_connection()

    discover_schema()

    get_schema()

    read_rows()

    write_rows()

    create_schema()

    create_table()

    count_rows()

    checksum()

    close()

Connector capabilities must be declared.

Example:

{
  "supports_incremental": true,
  "supports_transactions": true,
  "supports_bulk_read": true,
  "supports_bulk_write": true,
  "supports_schema_discovery": true,
  "supports_parallelism": true,
  "supports_upsert": true,
  "supports_delete": false
}

Also expose connector-specific limits:

{
  "maxBatchSize": 5000,
  "maxConnections": 10,
  "maxConcurrency": 4
}

The migration engine must use these capabilities rather than hard-coding connector-specific assumptions.

11. Universal Schema Model
Create a normalized schema representation that works across databases, APIs, CRM systems, and ORMs.

Example:

{
  "entity": "Customer",
  "fields": [
    {
      "name": "id",
      "type": "uuid",
      "nullable": false,
      "primaryKey": true
    },
    {
      "name": "email",
      "type": "string",
      "nullable": false,
      "maxLength": 255,
      "unique": true,
      "format": "email"
    }
  ]
}

The Universal Schema Model must capture:

Field name
Type
Nullable
Required
Default
Primary key
Foreign key
Unique
Indexed
Generated
Computed
Min value
Max value
Min length
Max length
Precision
Scale
Enum/accepted values
Format
Pattern
Relationship
Source-specific type
Destination-specific type
12. Universal Type System
Do not map every database directly to every other database.

Use:

SOURCE TYPE
     ↓
UNIVERSAL TYPE
     ↓
DESTINATION TYPE

Initial Universal Types:

string
text
integer
bigint
decimal
float
boolean
date
time
datetime
timestamp
uuid
binary
json
xml
array
object
enum
geography
geometry
unknown

Example:

VARCHAR(500)
    ↓
string(maxLength=500)
    ↓
NVARCHAR(500)

Another:

PostgreSQL UUID
    ↓
uuid
    ↓
SQL Server UNIQUEIDENTIFIER

Type mappings must carry constraint information.

Example:

{
  "type": "decimal",
  "precision": 18,
  "scale": 4,
  "nullable": false
}

13. Constraint Engine
Constraints must be a first-class component.

Detect and represent:

Structural Constraints
Required
Nullable
Primary key
Foreign key
Unique
Indexed
Value Constraints
Enum
Accepted values
Minimum
Maximum
Minimum length
Maximum length
Regex/pattern
Format
Email
URL
UUID
Date range
Numeric Constraints
Precision
Scale
Signed/unsigned
Min/max
Database Constraints
CHECK
DEFAULT
Generated fields
Identity
Auto increment
Computed fields
The constraint engine must compare source and destination requirements.

14. Constraint-Aware Mapping
When the user maps:

customers.email
        ↓
Contact.Email

the platform must automatically compare constraints.

Example:

SOURCE
VARCHAR(500)
nullable = true

DESTINATION
VARCHAR(255)
nullable = false
unique = true

Display:

⚠ Potential Issues

• Source allows NULL but destination does not.
• Source allows 500 characters but destination allows 255.
• Destination requires unique values.

Provide remediation options:

Replace NULL
Truncate
Reject invalid rows
Set default
Transform
Custom value mapping

Do not silently alter customer data.

15. Accepted Values / Enum Mapping
Support explicit accepted values.

Example:

{
  "field": "status",
  "type": "enum",
  "allowedValues": [
    "active",
    "inactive",
    "pending"
  ]
}

Allow mappings:

active    → Active
inactive  → Inactive
pending   → Pending

or:

{
  "active": "A",
  "inactive": "I",
  "pending": "P"
}

The system should identify values in source data that are not accepted by the destination.

16. ORM / Application Model Mapping
Support ORM-style or application-model mapping without tightly coupling the platform to one ORM.

Use:

APPLICATION MODEL
        ↕
UNIVERSAL MODEL
        ↕
DATABASE / API MODEL

Example:

class Customer {
    id: UUID;
    email: string;
    firstName: string;
    lastName: string;
    status: CustomerStatus;
}

could map to:

PostgreSQL
customers
 ├── id
 ├── email
 ├── first_name
 ├── last_name
 └── status

and then:

Salesforce
Contact
 ├── Id
 ├── Email
 ├── FirstName
 ├── LastName
 └── Status__c

Support model/property mapping:

Customer.firstName
       ↕
customer.first_name
       ↕
Contact.FirstName

Design the system to eventually support:

SQLAlchemy
Entity Framework
Hibernate/JPA
Prisma
Django ORM
Rails ActiveRecord
OpenAPI/JSON models
GraphQL models
Do not require an ORM to use UniversalMigrate.

17. Relationship Mapping
Relationships must be first-class.

Support:

One-to-one
One-to-many
Many-to-many
Foreign keys
Junction tables
Parent/child relationships
Embedded documents
Nested JSON
Example:

customers.id
      ↓
orders.customer_id

During migration, source and destination IDs may differ.

Implement an identity translation mechanism:

SOURCE ID → DESTINATION ID

Example:

Source customer ID: 928374
Destination customer ID: 1827

orders.customer_id
928374
   ↓
1827

This is essential for relational migrations.

18. Schema Mapping UI
Create a fast visual mapping interface.

Example:

SOURCE                         DESTINATION

customers.id       ────────→  Contact.ExternalId

customers.email    ────────→  Contact.Email
                              ⚠ nullable mismatch

customers.name     ────────→  Contact.Name
                              ✓ compatible

customers.status   ────────→  Contact.Status
                              ⚙ value mapping

customers.created  ────────→  Contact.CreatedDate
                              ⚙ timezone conversion

Features:

Drag-and-drop mapping
Auto-map
Manual mapping
Field search
Filters
Type display
Constraint display
Relationship visualization
Validation indicators
Transformation configuration
19. Intelligent Auto-Mapping
Automatically suggest mappings based on:

Exact field name
Case-insensitive name
Normalized name
ORM/property names
Compatible types
Relationship metadata
Semantic hints
Fuzzy matching
Display confidence:

first_name → FirstName       99%
last_name  → LastName        99%
email      → Email            98%
created_at → CreatedDate      94%
cust_id    → ExternalId       87%

Do not automatically accept low-confidence mappings.

Ambiguous mappings require user confirmation.

20. Transformation Engine
Implement a small declarative transformation engine.

Initial transformations:

trim
lowercase
uppercase
replace
regex
substring
cast
formatDate
parseDate
mapValue
defaultValue
coalesce
concatenate
split
conditional
hash

Example:

{
  "source": "customer.email",
  "destination": "Contact.Email",
  "transform": [
    "trim",
    "lowercase"
  ]
}

Value mapping:

{
  "source": "customer.status",
  "destination": "Account.Status__c",
  "map": {
    "active": "Active",
    "inactive": "Inactive"
  }
}

Do not execute arbitrary user code in migration workers.

If custom scripting is introduced later, run it inside a separate hardened sandbox.

21. Validation Pipeline
Validation must happen before expensive migration work.

Use three levels.

Level 1 — Schema Validation
Check:

Type compatibility
Required fields
Nullability
Length
Precision
Scale
Enum values
Relationships
Uniqueness
Defaults
Unsupported features
Level 2 — Sample Validation
Run a configurable sample.

Example:

Records tested: 10,000

Valid:     9,821
Warnings:    143
Errors:      36

Level 3 — Full Preflight
For large migrations, optionally inspect the entire source without transferring it.

Example:

Customers
2,483,921 records

Potential failures:

Email > 255 characters     183
NULL status                 27
Invalid enum                 8
Duplicate email            421
Invalid UUID                 3

Allow users to resolve problems before migration.

22. Migration Modes
Support:

Full Migration
Copy all selected records.

Schema Only
Create destination schema without data.

Data Only
Copy data into an existing schema.

Incremental
Where supported, migrate records changed after a configured timestamp/key.

Upsert
Insert or update using configured keys.

Preview
Process a sample without committing the full migration.

Do not claim incremental or CDC support where the connector cannot reliably provide it.

23. Migration Engine
The core pipeline:

CONNECT
   ↓
DISCOVER
   ↓
PLAN
   ↓
CREATE DESTINATION SCHEMA
   ↓
READ SOURCE
   ↓
TRANSFORM
   ↓
VALIDATE
   ↓
WRITE DESTINATION
   ↓
CHECKPOINT
   ↓
VERIFY

Requirements:

Streaming where possible
Batching
Parallel processing
Backpressure
Retry
Cancellation
Checkpointing
Resume
Idempotency
Never load an entire database into memory.

24. Large Dataset Handling
Use key-based pagination where possible.

Prefer:

WHERE id > :last_id
ORDER BY id
LIMIT :batch_size

over:

OFFSET 10000000

Support configurable:

batch_size
workers
max_connections
max_rows_per_second
max_runtime

Allow partitioned processing for large tables.

Example:

customers 0–1M
customers 1M–2M
customers 2M–3M

Partitions must be independently retryable.

25. Checkpointing
Store:

migration_id
table
partition
last_processed_key
rows_processed
timestamp
status

If a worker crashes:

WORKER FAILURE
      ↓
RETRY
      ↓
LOAD CHECKPOINT
      ↓
RESUME

Use idempotent writes or upserts wherever possible.

26. Data Verification
Verification is mandatory.

Support:

Row Counts
Source:      1,250,000
Destination: 1,250,000
PASS

Schema Comparison
Compare:

Tables
Fields
Types
Nullability
Primary keys
Foreign keys
Indexes
Checksums
Where practical, calculate deterministic checksums.

Sample Comparison
Compare selected records between source and destination.

Constraint Verification
Verify:

Required values
Enum values
Unique constraints
Relationships
Length constraints
Generate a verification report.

27. Audit Logging
Log every important action.

Examples:

USER_LOGIN
PROJECT_CREATED
CONNECTION_CREATED
CONNECTION_TESTED
SCHEMA_DISCOVERED
MAPPING_CREATED
MAPPING_CHANGED
TRANSFORMATION_CHANGED
MIGRATION_STARTED
MIGRATION_CANCELLED
MIGRATION_COMPLETED
DATA_ACCESSED
PROJECT_EXPIRED
PROJECT_DELETED

Audit fields:

timestamp
organization_id
user_id
project_id
migration_id
action
resource_type
resource_id
source_ip
user_agent
result
metadata

Never store:

Passwords
API tokens
Access tokens
Secret keys
Raw sensitive customer data
28. Secure Execution Environment
Every migration should run inside an isolated execution environment.

Minimum requirements:

Non-root container
CPU limits
Memory limits
Network restrictions
No unnecessary inbound access
Controlled outbound access
Ephemeral storage
Project-specific credentials
Automatic termination
Worker access should be restricted to:

Required source
Required destination
Control-plane APIs
Required object storage
Secret manager

Workers must not have broad cloud permissions.

29. Egress Security
Support project-specific egress policies.

Example:

Allowed destination:

10.20.0.10:5432
10.30.0.15:3306

Prevent:

Unexpected outbound access
SSRF
Cloud metadata access
Localhost access
Unauthorized private-network access
DNS rebinding attacks
Application-level validation is not sufficient.

Enforce network-level restrictions as well.

Support future:

Static egress IP
VPC peering
PrivateLink
VPN
Private endpoints
Customer-managed networking
30. Customer Data Handling
The control plane should primarily store:

schemas
metadata
mappings
transformations
configuration
job state
audit events
verification results

Avoid storing customer records permanently.

Preferred flow:

SOURCE
   ↓
EXECUTION WORKER
   ↓
DESTINATION

Do not implement:

SOURCE
   ↓
CONTROL PLANE DATABASE
   ↓
DESTINATION

unless a feature explicitly requires it.

Temporary data must have:

Defined retention
Encryption
Automatic deletion
Access restrictions
31. Project-Based Infrastructure
When a migration starts:

PROJECT
   ↓
Provision execution worker
   ↓
Inject temporary credentials
   ↓
Apply network policy
   ↓
Run migration
   ↓
Verify
   ↓
Generate report
   ↓
Destroy worker

After expiration:

Revoke credentials.
Stop workers.
Delete temporary storage.
Delete temporary infrastructure.
Remove network rules.
Record cleanup event.
Cleanup failures must be visible to administrators.

32. Frontend
Create a clean professional SaaS UI.

Primary navigation:

Dashboard
Projects
Templates
Connections
Audit Logs
Organization
Settings

Project workflow:

1. Overview
2. Source
3. Destination
4. Schema
5. Mapping
6. Constraints
7. Transformations
8. Review
9. Execute
10. Verify
11. Report

The interface should minimize clicks.

33. Project Dashboard
Display:

Active projects
Running migrations
Completed migrations
Failed migrations
Expiring projects
Recent activity
34. Migration Monitoring
Show real-time progress.

Example:

PostgreSQL → Snowflake

Status: RUNNING

Overall
████████████████░░░░ 78%

Tables

customers       100%
orders           82%
products        100%
transactions     64%

Rows

Processed: 8,421,392
Total:     10,782,000

Throughput

24,182 rows/sec

Errors: 12
Warnings: 34

Display logs with automatic secret/data redaction.

35. Error Handling
Standardize errors:

CONNECTION_ERROR
AUTHENTICATION_ERROR
PERMISSION_ERROR
SCHEMA_ERROR
TYPE_MAPPING_ERROR
CONSTRAINT_ERROR
TRANSFORMATION_ERROR
VALIDATION_ERROR
RATE_LIMIT_ERROR
NETWORK_ERROR
DESTINATION_ERROR
INTERNAL_ERROR

Every error should expose:

error_code
message
retryable
affected_resource
timestamp

Do not expose stack traces to normal users.

36. Templates
Templates should capture reusable migration patterns.

Examples:

PostgreSQL → Snowflake
MySQL → PostgreSQL
MySQL → BigQuery
SQL Server → PostgreSQL
MongoDB → PostgreSQL
Salesforce → Snowflake

A template can contain:

source connector
destination connector
model definitions
default mappings
type mappings
constraint mappings
transformations
relationship mappings
recommended settings

Templates must be versioned.

Allow users to export/import migration configurations.

37. Migration Configuration as Code
A migration should be representable as JSON/YAML.

Example:

source:
  connector: postgres
  schema: public

destination:
  connector: snowflake

models:
  - Customer

mappings:
  - source: customers.email
    destination: customer.email
    transforms:
      - trim
      - lowercase

  - source: customers.status
    destination: customer.status
    map:
      active: Active
      inactive: Inactive

validation:
  onError: reject

relationships:
  - source: customers.id
    destination: orders.customer_id

This configuration should be reusable.

A consultant should be able to:

Build migration
    ↓
Test migration
    ↓
Export configuration
    ↓
Reuse for another client/project

38. API
Provide REST APIs with OpenAPI documentation.

Core endpoints:

POST   /api/projects
GET    /api/projects
GET    /api/projects/{id}
DELETE /api/projects/{id}

POST   /api/projects/{id}/connections
POST   /api/connections/{id}/test

POST   /api/projects/{id}/schema/discover
GET    /api/projects/{id}/schema

GET    /api/projects/{id}/models
POST   /api/projects/{id}/models

GET    /api/projects/{id}/mappings
POST   /api/projects/{id}/mappings
PUT    /api/projects/{id}/mappings/{mapping_id}

POST   /api/projects/{id}/validate
POST   /api/projects/{id}/preview

POST   /api/projects/{id}/migrate
POST   /api/projects/{id}/cancel

GET    /api/projects/{id}/jobs
GET    /api/jobs/{id}

POST   /api/projects/{id}/verify
GET    /api/projects/{id}/verification

GET    /api/projects/{id}/audit

Use:

Consistent HTTP status codes
Request IDs
Pagination
Idempotency keys
Standardized error responses
39. Performance Controls
Allow:

batch size
worker count
max connections
max concurrency
max rows/sec
max runtime

Implement backpressure.

Never overwhelm a customer's database.

Connector-specific limits must override generic defaults.

40. Observability
Metrics:

migration_duration
rows_processed
bytes_processed
rows_per_second
migration_errors
connector_errors
active_workers
job_retries
verification_failures

Structured logs must contain:

timestamp
service
environment
request_id
organization_id
project_id
migration_id
severity
message

Use OpenTelemetry-compatible tracing.

Never put secrets or raw sensitive records in logs/traces.

41. Security Requirements
Implement:

TLS
Encryption at rest
KMS
Secret Manager
RBAC
Tenant isolation
Secure cookies
Rate limiting
Input validation
SQL injection prevention
SSRF protection
Security headers
Secure password hashing
Session expiration
Least-privilege IAM
Dependency scanning
Container scanning
Secret scanning
Audit logs
Treat all connection information supplied by users as untrusted.

Validate:

hostname
IP
port
database
protocol
credentials

Prevent access to unauthorized internal resources.

42. Testing
Unit Tests
Test:

Universal type system
Constraint engine
Mapping engine
Transformation engine
Connector interfaces
Relationship mapping
Identity translation
Checkpointing
Authorization
Integration Tests
Use real database containers where possible.

Test:

PostgreSQL → PostgreSQL
MySQL → PostgreSQL
SQL Server → PostgreSQL
MongoDB → PostgreSQL

Add cloud/API integrations separately.

Failure Tests
Simulate:

Database disconnect
Worker crash
Network timeout
Invalid credentials
Permission failure
Schema mismatch
Constraint violations
Invalid data
Duplicate records
Partial migration
Cancellation
Verify safe resume.

Security Tests
Test:

Tenant isolation
Authorization bypass
SSRF
SQL injection
Secret leakage
Rate limiting
Network restrictions
43. Repository Structure
Use a clean monorepo:

universalmigrate/

├── apps/
│   ├── web/
│   └── api/
│
├── packages/
│   ├── connector-sdk/
│   ├── migration-engine/
│   ├── schema-model/
│   ├── constraint-engine/
│   ├── mapping-engine/
│   ├── transformation-engine/
│   ├── model-engine/
│   ├── auth/
│   └── shared/
│
├── connectors/
│   ├── postgres/
│   ├── mysql/
│   ├── sqlserver/
│   ├── oracle/
│   ├── mongodb/
│   ├── cassandra/
│   ├── snowflake/
│   ├── bigquery/
│   └── salesforce/
│
├── infrastructure/
│   ├── terraform/
│   ├── docker/
│   └── environments/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── security/
│
└── docs/

44. Local Development
Provide:

docker-compose.yml
.env.example
Makefile
database migrations
seed data
test databases

A developer should be able to run:

make setup
make dev

and access the complete application.

Never put real credentials in the repository.

45. CI/CD
CI must run:

lint
type checking
unit tests
integration tests
security tests
dependency scanning
secret scanning
container scanning
build

Production deployment requires successful checks.

46. UX Principles
UniversalMigrate should feel like a specialized professional migration tool, not a generic enterprise ETL platform.

Prioritize:

Speed
Simplicity
Strong defaults
Automatic discovery
Automatic mapping
Clear warnings
Minimal configuration
Progressive disclosure
Safe destructive actions
Visible validation
Clear migration progress
Avoid unnecessary configuration screens.

47. Critical Design Principle: Separate "Plan" From "Execution"
The platform should create a migration plan before running it.

SOURCE
  ↓
SCHEMA DISCOVERY
  ↓
UNIVERSAL MODEL
  ↓
MAPPING
  ↓
CONSTRAINT ANALYSIS
  ↓
TRANSFORMATIONS
  ↓
VALIDATION
  ↓
MIGRATION PLAN
  ↓
USER APPROVAL
  ↓
EXECUTION

The migration plan should clearly state:

Tables selected
Fields mapped
Fields ignored
Fields created
Type conversions
Constraint conflicts
Transformations
Relationship mappings
Potential data loss
Estimated records
Estimated size
Connector limitations

The user should never discover major compatibility problems only after migration begins.

48. Data Loss Protection
UniversalMigrate must be conservative.

If:

SOURCE:
VARCHAR(500)

DESTINATION:
VARCHAR(255)

do not automatically truncate.

Display:

⚠ Potential Data Loss

183 source values exceed destination length.

Choose:

[Reject Records]
[Truncate]
[Transform]
[Cancel]

Similarly, if a nullable source field maps to a required destination field:

⚠ 27 records contain NULL.

Choose:

[Default Value]
[Transform]
[Reject Records]
[Cancel]

Every potentially destructive transformation must be explicit.

49. Migration Preview
Before executing a migration, provide a preview.

Show:

Source → Destination

Tables: 42
Fields: 384
Mapped: 361
Ignored: 14
Generated: 9

Warnings: 17
Errors: 0

Estimated records:
12,482,921

Estimated data:
184 GB

Allow the user to inspect representative transformed records:

SOURCE

{
  "first_name": " JOHN ",
  "email": "USER@EXAMPLE.COM",
  "status": "active"
}

        ↓

TRANSFORMED

{
  "firstName": "JOHN",
  "email": "user@example.com",
  "status": "Active"
}

This should be one of the key UX differentiators.

50. MVP Development Order
Do not build all connectors and enterprise functionality simultaneously.

Phase 1 — Foundation
Implement:

Monorepo
Frontend
Backend
PostgreSQL control-plane database
Authentication
Organizations
RBAC
Projects
Audit logging
Phase 2 — Universal Schema
Implement:

Connector SDK
Universal type system
Schema model
Constraint model
PostgreSQL connector
MySQL connector
Schema discovery
Phase 3 — Mapping
Implement:

Auto mapping
Manual mapping
Constraint-aware mapping
Type conversion
Relationship mapping
Value mappings
Transformation engine
Phase 4 — Migration Engine
Implement:

Batch processing
Streaming
Checkpoints
Retry
Resume
Cancellation
Progress tracking
PostgreSQL → PostgreSQL
MySQL → PostgreSQL
Phase 5 — Preview and Verification
Implement:

Migration plans
Sample validation
Preflight validation
Preview records
Row-count verification
Schema verification
Sample comparison
Phase 6 — Secure Execution
Implement:

Ephemeral workers
Secret injection
Network policies
Static egress
Resource limits
Automatic cleanup
Phase 7 — Additional Connectors
Implement:

SQL Server
MongoDB
Salesforce
Snowflake
BigQuery
Oracle
Cassandra
Phase 8 — Advanced Features
Implement:

ORM model imports
SSO/OIDC
Private networking
Advanced incremental migration
CDC where appropriate
Advanced templates
Enterprise policies
51. MVP Definition of Done
A user must be able to complete this workflow end-to-end:

SIGN IN
   ↓
CREATE PROJECT
   ↓
CONFIGURE SOURCE
   ↓
CONFIGURE DESTINATION
   ↓
TEST CONNECTIONS
   ↓
DISCOVER SCHEMA
   ↓
GENERATE UNIVERSAL MODEL
   ↓
DETECT TYPES + CONSTRAINTS
   ↓
AUTO MAP
   ↓
REVIEW MAPPINGS
   ↓
REVIEW CONSTRAINT WARNINGS
   ↓
CONFIGURE TRANSFORMATIONS
   ↓
PREVIEW RECORDS
   ↓
RUN PREFLIGHT
   ↓
GENERATE MIGRATION PLAN
   ↓
APPROVE
   ↓
PROVISION EPHEMERAL WORKER
   ↓
MIGRATE
   ↓
MONITOR
   ↓
CHECKPOINT / RETRY IF REQUIRED
   ↓
VERIFY
   ↓
GENERATE REPORT
   ↓
CLEAN UP

Every stage must be functional.

Do not use mock implementations for core functionality.

52. AI Coding Agent Rules
When implementing UniversalMigrate:

Build the smallest working vertical slice first.

Do not build fake connectors.

Do not hard-code credentials.

Never expose credentials to the frontend.

Never log secrets.

Do not store customer data in the control plane unless explicitly required.

Do not load entire datasets into memory.

Do not execute arbitrary user code.

Do not bypass authorization for convenience.

Treat all connection parameters as untrusted input.

Implement network-level security in addition to application validation.

Do not silently truncate or transform customer data.

Flag potential data loss before execution.

Make migrations resumable.

Make migration operations idempotent wherever possible.

Keep connector-specific logic inside connectors.

Keep mapping logic independent of connectors.

Keep the Universal Schema Model independent of any individual database.

Every production feature requires tests.

Every security-sensitive operation requires audit logging.

Prefer declarative configuration over custom scripting.

Prefer ephemeral infrastructure over permanent infrastructure.

Prefer metadata persistence over customer-data persistence.

Use secure defaults.

Do not claim regulatory/compliance certification unless it has actually been achieved.

Do not silently skip requirements.

If a requirement cannot be implemented safely, stop and document the limitation rather than implementing an insecure workaround.

53. First Build Task
Begin by implementing the following complete vertical slice:

User Login
    ↓
Create Project
    ↓
PostgreSQL Source
    ↓
PostgreSQL Destination
    ↓
Connection Test
    ↓
Schema Discovery
    ↓
Universal Schema Generation
    ↓
Constraint Discovery
    ↓
Automatic Field Mapping
    ↓
Constraint Compatibility Analysis
    ↓
Manual Mapping Adjustment
    ↓
Simple Transformations
    ↓
Migration Preview
    ↓
Preflight Validation
    ↓
Migration Plan
    ↓
Execute
    ↓
Progress Tracking
    ↓
Checkpointing
    ↓
Verification
    ↓
Audit Log
    ↓
Cleanup

Do not proceed to broad connector development until this workflow is working reliably.

54. Product Positioning
The resulting product should be optimized around this proposition:

UniversalMigrate is a secure, temporary migration workspace that understands schemas, constraints, relationships and application models, automatically builds the migration plan, moves the data through an isolated execution environment, verifies the result, and then gets out of the way.

It should be:

FAST
LIGHTWEIGHT
SECURE
METADATA-DRIVEN
CONSTRAINT-AWARE
MODEL-AWARE
CONNECTOR-AGNOSTIC
AUDITABLE
DISPOSABLE

Avoid turning UniversalMigrate into a heavyweight permanent data integration platform.

The core competitive advantage is rapid, secure, intelligent migration without long-term infrastructure commitment.

The important addition here is that the Universal Schema Model + Constraint Engine + Mapping Engine should sit between the connectors and migration engine. That gives you a clean abstraction where PostgreSQL, Salesforce, MongoDB, an ORM model, etc. can all be translated into a common representation before the migration plan is generated. This is what makes the platform both extensible and lightweight rather than turning into a collection of connector-specific rules.



