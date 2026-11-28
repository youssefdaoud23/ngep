FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt && groupadd -g 10001 studio && useradd -u 10001 -g studio -M studio && mkdir /data /vault && chown studio:studio /data /vault && chmod 700 /vault
COPY studio.py api_designer.py automation.py ai_builder.py sap_connector.py identity.py vault.py oidc.py analytics.py business_rules.py agent_access.py database.py migrate_database.py data_query.py sap_demo.py sap_transactions.py offline_sync.py app_package.py diagnostics.py backup.py migration_analyzer.py /app/
COPY web /app/web
USER studio
EXPOSE 8080
CMD ["python","studio.py"]
