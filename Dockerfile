# Reproduction environment: Ubuntu 24.04, gcc/gcov 13.3, Python 3 (standard library only).
# See README section 4 for how to build and run it.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      gcc libc6-dev python3 git ca-certificates util-linux bash coreutils \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /work/llm-debloat-bench
COPY . .
CMD ["./run_all.sh"]
