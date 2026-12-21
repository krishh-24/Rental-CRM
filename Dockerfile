# PostgreSQL Database Dockerfile for Rental CRM
FROM postgres:16-alpine

# Environment defaults matching .env.example
ENV POSTGRES_DB=rental_crm \
    POSTGRES_USER=rental_user \
    POSTGRES_PASSWORD=rental_password

# Expose default PostgreSQL port
EXPOSE 5432
