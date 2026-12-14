# Image Spinnaker's deploy jobs run: helm + kubectl.
ARG BASE_IMAGE=public.ecr.aws/docker/library/alpine:3.22
FROM ${BASE_IMAGE}
RUN apk add --no-cache helm kubectl curl
USER 65534
