FROM python:3.11-slim
WORKDIR /workspace
COPY environment/requirements.lock /tmp/requirements.lock
RUN pip install --no-cache-dir -r /tmp/requirements.lock
COPY . /workspace
ENV PYTHONPATH=/workspace/environment/app
CMD ["bash", "-c", "bash solution/solve.sh && bash tests/test.sh"]
