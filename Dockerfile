FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY prompts ./prompts

RUN pip install .

# At runtime, mount your plan and pass GEMINI_API_KEY:
#   docker run --rm \
#     -e GEMINI_API_KEY=$GEMINI_API_KEY \
#     -v "$PWD/samples:/work" \
#     priorityjudge score /work/sample_plan.md
WORKDIR /work
ENTRYPOINT ["priorityjudge"]
CMD ["--help"]
