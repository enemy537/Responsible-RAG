import os
import json
from transformers import AutoTokenizer, AutoModel
import torch

# Load model and tokenizer globally for warm start reuse
MODEL_NAME = os.environ.get("MODEL_NAME", "BAAI/bge-large-en-v1.5")
tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
model = AutoModel.from_pretrained(MODEL_NAME)

def lambda_handler(event, context):
    try:
        body = json.loads(event.get("body", "{}"))
        text = body.get("text", "")
        
        if not text:
            return {"statusCode": 400, "body": json.dumps({"error": "No text provided"})}
        
        # Tokenize and compute embeddings
        inputs = tokenizer(text, padding=True, truncation=True, return_tensors="pt")
        with torch.no_grad():
            outputs = model(**inputs)
            # Mean pooling or CLS token extraction
            embeddings = outputs.last_hidden_state.mean(dim=1).squeeze().tolist()
            
        return {
            "statusCode": 200,
            "body": json.dumps({"embeddings": embeddings})
        }
    except Exception as e:
        return {"statusCode": 500, "body": json.dumps({"error": str(e)})}
