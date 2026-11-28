FROM node:24.22.3-bookworm@sha256:49f7adaf9f1574bc45c20ea317139b39a59d7e758d0e93745e112fd85cb42623 AS hermes

# Use the same pinned Hermes source and Python as the managed HomeCompute release.
ADD --checksum=sha256:0250ce85c071ebceefc5b9d1b58a7a52f71d2849a6ef1d0a70af07d108ef08dc https://codeload.github.com/NousResearch/hermes-agent/tar.gz/2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19 /tmp/hermes.tar.gz
ADD --checksum=sha256:dfa4c5a40c47f338f41658017be550c72247c391e6bfb1fa4da03ebc8451abdf https://github.com/astral-sh/python-build-standalone/releases/download/20261021/cpython-3.14.9+20261021-x86_64-unknown-linux-gnu-install_only.tar.gz /tmp/python.tar.gz
WORKDIR /opt/hermes
COPY hermes-code-review.patch /tmp/hermes-code-review.patch
RUN mkdir python-runtime \
    && tar -xzf /tmp/hermes.tar.gz --strip-components=1 -C /opt/hermes \
    && tar -xzf /tmp/python.tar.gz --strip-components=1 -C python-runtime \
    && git apply /tmp/hermes-code-review.patch \
    && HERMES_HOME=/tmp/hermes-build python-runtime/bin/python3 -m pm.build_env \
        --source /opt/hermes --python /opt/hermes/python-runtime/bin/python3 \
        --out /opt/hermes/.venv --sealed --extra acp \
    && python-runtime/bin/python3 scripts/write_install_stamp.py \
        --output /opt/hermes/install-stamp.json --commit 2bd378ed1b8d6bf2192cb26e0a55ff3091e6bd19 \
        --base-version 0.23.0 --distance 0 --dirty --source homecompute --distribution docker --update-mechanism external \
    && chmod -R a+rX .venv python-runtime \
    && rm -rf tests website .github

FROM ghcr.io/getpaseo/paseo:0.18.1@sha256:e9f76774d008f3eed51c08e4fc16905874031735e7cf527cc013b3ec4dc529f7

RUN set -eux; \
    cd /tmp; \
    curl -fLsS --retry 3 -o opencode.tgz https://github.com/anomalyco/opencode/releases/download/v2.3.2/opencode-linux-x64.tar.gz; \
    curl -fLsS --retry 3 -o codex.tgz https://registry.npmjs.org/@openai/codex/-/codex-0.171.0-linux-x64.tgz; \
    echo '563b5d663637226b6e3bb4bb6803281bc39b0d2cd88db06d674b6420aab009b0  opencode.tgz' | sha256sum -c -; \
    echo 'e13d67afb0533cc6160b5f4140e4ad07e2acd87adbaa081bbf69b82e90cf4e55  codex.tgz' | sha256sum -c -; \
    tar xzf opencode.tgz --no-same-owner -C /usr/local/bin opencode; \
    mkdir -p /usr/local/lib/codex; \
    tar xzf codex.tgz --no-same-owner --strip-components=3 -C /usr/local/lib/codex \
        package/vendor/x86_64-unknown-linux-musl; \
    ln -s /usr/local/lib/codex/bin/codex /usr/local/bin/codex; \
    rm opencode.tgz codex.tgz; \
    groupadd --gid 12074 homecompute-paseo; \
    useradd --uid 12074 --gid 12074 --home-dir /home/paseo --no-create-home --shell /bin/bash homecompute-paseo

COPY --from=hermes /opt/hermes /opt/hermes
RUN ln -s /opt/hermes/python-runtime/bin/python3 /usr/local/bin/python3
COPY --chmod=0555 hermes-code-review.py /usr/local/bin/hermes-code-review
COPY --chmod=0555 read-github-backlog.py /usr/local/bin/paseo-github-backlog
COPY projects.json register-projects.py /etc/paseo/
USER 12074:12074
