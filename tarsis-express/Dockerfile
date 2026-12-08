FROM python:3.13-slim
WORKDIR /app
COPY app.py .
COPY static static
RUN useradd -m tarsis && mkdir /data && chown tarsis:tarsis /data
USER tarsis
ENV DATA_DIR=/data PORT=8080
EXPOSE 8080
CMD ["python","app.py"]
