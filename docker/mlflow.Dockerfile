FROM python:3.11-slim AS build
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
# SQLAlchemy dipin: mlflow 2.22.5 gagal diimpor dengan SQLAlchemy 2.1.x (FallbackAsyncAdaptedQueuePool)
RUN pip install --no-cache-dir mlflow==2.22.5 "sqlalchemy==2.0.59"

FROM python:3.11-slim
ENV PATH=/opt/venv/bin:$PATH \
    MLFLOW_BACKEND_STORE_URI=sqlite:////mlflow/mlflow.db \
    MLFLOW_ARTIFACTS_DESTINATION=/mlflow/artifacts \
    MLFLOW_SERVE_ARTIFACTS=true
RUN useradd --uid 10001 --create-home app && mkdir -p /mlflow && chown 10001:10001 /mlflow
COPY --from=build /opt/venv /opt/venv
USER 10001
WORKDIR /mlflow
EXPOSE 5000
CMD ["mlflow", "server", "--host", "0.0.0.0", "--port", "5000", "--workers", "1"]
