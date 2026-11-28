FROM node:22-bookworm-slim AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/tsconfig.json frontend/vite.config.mjs ./
COPY frontend/src/designer.tsx frontend/src/workflow.tsx frontend/src/inspector.tsx ./src/
RUN npm run build
FROM python:3.12-slim AS ui5-build
COPY tools/build_ui5.py /tmp/build_ui5.py
RUN python /tmp/build_ui5.py /ui5-runtime
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt && groupadd -g 10001 studio && useradd -u 10001 -g studio -M studio && mkdir /data /vault && chown studio:studio /data /vault && chmod 700 /vault
COPY studio.py api_designer.py automation.py native_workflow.py workflow_store.py workflow_runs.py reusable_blocks.py samples.py ai_builder.py sap_connector.py identity.py vault.py oidc.py analytics.py business_rules.py agent_access.py database.py migrate_database.py data_query.py sap_demo.py sap_transactions.py offline_sync.py app_package.py diagnostics.py backup.py migration_analyzer.py migration_bundle.py planet9_inventory.py planet9_conversion.py ui5_assets.py request_json.py /app/
COPY web/index.html web/studio.js web/style.css web/offline.js web/sw.js web/manifest.webmanifest web/icon.svg web/ui5-preview.html web/ui5-preview.js web/ui5-preview.css /app/web/
COPY --from=frontend-build /build/web/generated /app/web/generated
COPY --from=ui5-build /ui5-runtime /app/web/ui5-runtime
USER studio
EXPOSE 8080
CMD ["python","studio.py"]
