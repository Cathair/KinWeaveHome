FROM ghcr.io/home-assistant/base-python:3.14-alpine3.24

WORKDIR /app
ENV PYTHONUNBUFFERED=1

COPY app /app/app
COPY run.sh /run.sh
RUN chmod 0755 /run.sh

EXPOSE 8098 8099
CMD ["/run.sh"]
