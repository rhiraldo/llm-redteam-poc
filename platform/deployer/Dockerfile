# Image Spinnaker's deploy jobs run: helm + kubectl.
ARG BASE_IMAGE=public.ecr.aws/docker/library/alpine:3.22
FROM ${BASE_IMAGE}
RUN apk add --no-cache helm kubectl curl
# nobody's home is /, which isn't writable; give helm and kubectl a writable home.
ENV HOME=/tmp \
    HELM_CACHE_HOME=/tmp/.cache/helm \
    HELM_CONFIG_HOME=/tmp/.config/helm \
    HELM_DATA_HOME=/tmp/.local/share/helm
USER 65534
