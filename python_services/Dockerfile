# python_services/Dockerfile
FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y libpq-dev gcc

# Set working directory
WORKDIR /app

# Copy everything from project root into the container (including QuestDB, .env, python_services, requirements.txt)
COPY . .

# Install Python dependencies (from the root-level requirements.txt)
RUN pip install --upgrade pip
RUN pip install --no-cache-dir -r /app/requirements.txt
