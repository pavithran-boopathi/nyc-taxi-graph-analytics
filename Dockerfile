FROM ubuntu:22.04

ARG DEBIAN_FRONTEND=noninteractive
ARG NEO4J_VERSION=1:2025.08.0
ARG GDS_VERSION=2.21.0
# Demo credential for a local container. Override with --build-arg NEO4J_PASSWORD=...
ARG NEO4J_PASSWORD=taxigraph

ENV NEO4J_PASSWORD=${NEO4J_PASSWORD} \
    JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64 \
    PYTHONPATH=/app/src

# --- Neo4j + Java + Python ---------------------------------------------------
RUN apt-get update && \
    apt-get install -y wget gnupg software-properties-common && \
    wget -O - https://debian.neo4j.com/neotechnology.gpg.key | apt-key add - && \
    echo 'deb https://debian.neo4j.com stable latest' > /etc/apt/sources.list.d/neo4j.list && \
    add-apt-repository universe && \
    apt-get update && \
    apt-get install -y nano unzip neo4j=${NEO4J_VERSION} python3-pip openjdk-21-jdk && \
    apt-get autoremove -y && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

# --- Graph Data Science plugin ----------------------------------------------
RUN wget -O /var/lib/neo4j/plugins/neo4j-graph-data-science-${GDS_VERSION}.jar \
    https://github.com/neo4j/graph-data-science/releases/download/${GDS_VERSION}/neo4j-graph-data-science-${GDS_VERSION}.jar

RUN echo "server.default_listen_address=0.0.0.0" >> /etc/neo4j/neo4j.conf && \
    echo "dbms.security.procedures.unrestricted=apoc.*,gds.*" >> /etc/neo4j/neo4j.conf && \
    echo "dbms.security.procedures.allowlist=apoc.*,gds.*" >> /etc/neo4j/neo4j.conf && \
    neo4j-admin dbms set-initial-password "${NEO4J_PASSWORD}"

# --- Application -------------------------------------------------------------
WORKDIR /app

RUN mkdir -p data && \
    wget -O data/yellow_tripdata_2022-03.parquet \
    https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2022-03.parquet

COPY requirements.txt .
RUN pip3 install --no-cache-dir --upgrade pip && \
    pip3 install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY docker/load_graph.sh docker/load_graph.sh

# Load the graph at build time so the image ships with data inside.
RUN chmod +x docker/load_graph.sh && docker/load_graph.sh data/yellow_tripdata_2022-03.parquet

EXPOSE 7474 7687

CMD ["/bin/bash", "-c", "neo4j start && tail -f /dev/null"]
