SHELL := /bin/bash
OWNER         ?= local
REGISTRY      ?= ghcr.io/$(OWNER)
MODEL_VERSION ?= ppocrv4-latin
GIT_SHA       := $(shell git rev-parse --short HEAD 2>/dev/null || echo nogit)
TAG           ?= $(MODEL_VERSION)-$(GIT_SHA)
NS            := receipt-ocr
SERVICES      := frontend backend-api ocr-service mlflow
COMPOSE       := docker compose -f docker/docker-compose.yml --env-file docker/.env
export REGISTRY TAG

.PHONY: help test samples build push size up down minikube-start load-images secrets configs deploy undeploy smoke selfheal profile scenarios hpa-test analyze dashboard

help:  ## daftar target
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

test:  ## uji unit (parser, metrik)
	python -m pytest -q app/backend-api/tests model/tests

samples:  ## nota sintetis untuk profiling/load test
	python experiments/make_sample_images.py --out experiments/samples

build:  ## build semua image (tag: versi-model + git SHA)
	@for s in $(SERVICES); do docker build -f docker/$$s.Dockerfile -t $(REGISTRY)/receipt-ocr-$$s:$(TAG) . || exit 1; done

push:  ## push ke GHCR (docker login ghcr.io dulu; paket harus public atau cluster diberi imagePullSecret)
	@for s in $(SERVICES); do docker push $(REGISTRY)/receipt-ocr-$$s:$(TAG) || exit 1; done

size:  ## catat ukuran image (bukti Docker)
	@for s in $(SERVICES); do docker images --format "$$s {{.Repository}}:{{.Tag}} {{.Size}}" $(REGISTRY)/receipt-ocr-$$s:$(TAG); done | tee docs/image-sizes.txt

up:  ## jalankan seluruh sistem lokal (docker compose)
	test -f docker/.env || { echo "Salin docker/.env.example ke docker/.env dan isi password"; exit 1; }
	REGISTRY=$(REGISTRY) TAG=$(TAG) $(COMPOSE) up -d --build
	@echo "Aplikasi http://localhost:8080 | MLflow http://localhost:5000 | Prometheus http://localhost:9090"

down:
	$(COMPOSE) down

minikube-start:  ## cluster lokal + metrics-server (wajib untuk HPA)
	minikube start --driver=docker --cpus=4 --memory=6g --container-runtime=containerd
	minikube addons enable metrics-server

load-images:  ## alternatif tanpa registry: muat image lokal ke minikube
	@for s in $(SERVICES); do minikube image load $(REGISTRY)/receipt-ocr-$$s:$(TAG); done

secrets:  ## buat Secret dari env: POSTGRES_PASSWORD, GRAFANA_ADMIN_PASSWORD
	@: $${POSTGRES_PASSWORD:?export POSTGRES_PASSWORD} $${GRAFANA_ADMIN_PASSWORD:?export GRAFANA_ADMIN_PASSWORD}
	kubectl apply -f k8s/00-namespace.yaml
	kubectl -n $(NS) create secret generic app-secret --dry-run=client -o yaml \
	  --from-literal=POSTGRES_PASSWORD="$$POSTGRES_PASSWORD" \
	  --from-literal=DATABASE_URL="postgresql+psycopg2://receipt:$$POSTGRES_PASSWORD@postgres:5432/receipt" \
	  --from-literal=GF_SECURITY_ADMIN_PASSWORD="$$GRAFANA_ADMIN_PASSWORD" | kubectl apply -f -

dashboard:  ## regenerasi JSON dashboard Grafana
	python scripts/gen_dashboard.py

configs:  ## ConfigMap dari berkas (nginx.conf, dashboard) agar satu sumber dengan image
	kubectl apply -f k8s/00-namespace.yaml
	kubectl -n $(NS) create configmap frontend-nginx --from-file=default.conf=app/frontend/nginx.conf --dry-run=client -o yaml | kubectl apply -f -
	kubectl -n $(NS) create configmap grafana-dashboards --from-file=docker/grafana/receipt-ocr.json --dry-run=client -o yaml | kubectl apply -f -

deploy: configs  ## terapkan semua manifest (butuh `make secrets` sekali)
	@kubectl -n $(NS) get secret app-secret >/dev/null 2>&1 || { echo "Jalankan: make secrets"; exit 1; }
	for f in k8s/*.yaml; do cat $$f; printf '\n---\n'; done | sed -e 's|__REGISTRY__|$(REGISTRY)|g' -e 's|__TAG__|$(TAG)|g' | kubectl apply -f -
	kubectl -n $(NS) rollout status deploy/postgres deploy/backend-api deploy/ocr-service deploy/frontend --timeout=600s
	@echo "Buka UI: minikube service frontend -n $(NS) --url   (atau kubectl -n $(NS) port-forward svc/frontend 8080:80)"

undeploy:
	kubectl delete ns $(NS)

smoke:  ## smoke test: health check + satu request OCR (BASE=http://localhost:8080)
	k8s/scripts/smoke_test.sh

selfheal:  ## demonstrasi self-healing
	k8s/scripts/selfheal_demo.sh

profile:  ## profiling ocr-service (butuh port-forward 8001)
	python experiments/profile.py --images experiments/samples

scenarios:  ## load test 3 skenario x 3 ulangan
	experiments/run_scenarios.sh

hpa-test:  ## uji HPA
	experiments/run_hpa_test.sh

analyze:  ## tabel & grafik hasil eksperimen (butuh port-forward 9090)
	python experiments/analyze.py --prom http://localhost:9090 --mlflow-uri http://localhost:5000

profile-all:  ## profiling SEMUA container (jalankan saat cluster hidup + port-forward frontend)
	python experiments/profile_all.py --apply

dvc-init:  ## versioning data uji (setelah model/data terisi)
	dvc init && dvc add model/data/local model/data/sroie_test
