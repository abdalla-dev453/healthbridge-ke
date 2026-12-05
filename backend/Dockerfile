FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY migrations ./migrations
COPY wsgi.py ./wsgi.py

RUN addgroup --system healthbridge && adduser --system --ingroup healthbridge healthbridge \
    && mkdir -p /var/lib/healthbridge/review-uploads \
    && chown -R healthbridge:healthbridge /app /var/lib/healthbridge

USER healthbridge
EXPOSE 5000

# Database migrations are an explicit release step, not an application startup action.
CMD ["gunicorn", "-b", "0.0.0.0:5000", "wsgi:app"]
