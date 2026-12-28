FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f
WORKDIR /study
RUN pip install --only-binary=:all: --no-cache-dir fastapi==0.170.1 httpx==0.28.1
COPY source/docs_src/dependencies/tutorial005.py probe.py ./
ENTRYPOINT ["python","-B","probe.py"]
