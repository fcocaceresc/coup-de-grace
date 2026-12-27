FROM mcr.microsoft.com/devcontainers/python:3-3.15-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /uvx /bin/

ENV PYTHONUNBUFFERED 1

ARG GIT_FLOW_VERSION=2.1.0
ARG TARGETARCH

RUN curl -fL "https://github.com/gittower/git-flow-next/releases/download/v${GIT_FLOW_VERSION}/git-flow-next-v${GIT_FLOW_VERSION}-linux-${TARGETARCH}.tar.gz" \
        -o /tmp/git-flow.tar.gz \
    && tar -xzf /tmp/git-flow.tar.gz -C /usr/local/bin git-flow \
    && chmod +x /usr/local/bin/git-flow \
    && rm /tmp/git-flow.tar.gz
