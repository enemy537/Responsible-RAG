FROM public.ecr.aws/lambda/python:3.10


# Install dependencies
COPY requirements.txt ${LAMBDA_TASK_ROOT}
# 1. Instruct pip to look for CPU alternatives before checking PyPI binaries
ENV PIP_EXTRA_INDEX_URL=https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir -r requirements.txt

# Copy function code
COPY lambda_function.py ${LAMBDA_TASK_ROOT}

# Set the CMD to your handler
CMD [ "lambda_function.lambda_handler" ]
