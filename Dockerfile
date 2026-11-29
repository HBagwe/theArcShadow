FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY market_agent/ market_agent/
COPY market_agent_data/ market_agent_data/

EXPOSE 8080

CMD ["python", "-m", "market_agent.main", "--bot"]
