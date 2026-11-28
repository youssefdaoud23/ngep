FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd -g 10001 studio && useradd -u 10001 -g studio -M studio && mkdir /data && chown studio:studio /data
COPY studio.py api_designer.py automation.py ai_builder.py sap_connector.py identity.py /app/
COPY web /app/web
USER studio
EXPOSE 8080
CMD ["python","studio.py"]
