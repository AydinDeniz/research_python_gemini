import torch
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from datasets import load_dataset
from transformers import (
    BertTokenizer, 
    BertForSequenceClassification, 
    Trainer, 
    TrainingArguments,
    BertConfig
)

def main():
    # 1. Load a small subset of the IMDB dataset for demonstration
    print("[System] Loading dataset...")
    dataset = load_dataset("imdb", split={"train": "train[:100]", "test": "test[:10]"})

    # 2. Preprocessing: Tokenization and Padding
    model_name = "bert-base-uncased"
    tokenizer = BertTokenizer.from_pretrained(model_name)

    def tokenize_function(examples):
        return tokenizer(examples["text"], padding="max_length", truncation=True, max_length=128)

    print("[System] Tokenizing data...")
    tokenized_datasets = dataset.map(tokenize_function, batched=True)

    # 3. Load Pre-trained BERT Model
    print("[System] Initializing BERT for Sequence Classification...")
    model = BertForSequenceClassification.from_pretrained(model_name, num_labels=2)

    # 4. Define Training Arguments
    training_args = TrainingArguments(
        output_dir="./results",
        evaluation_strategy="epoch",
        learning_rate=2e-5,
        per_device_train_batch_size=8,
        num_train_epochs=1,
        weight_decay=0.01,
        logging_dir='./logs',
    )

    # 5. Initialize Trainer
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=tokenized_datasets["train"],
        eval_dataset=tokenized_datasets["test"],
    )

    # 6. Train and Evaluate
    print("[System] Starting fine-tuning...")
    trainer.train()
    
    metrics = trainer.evaluate()
    print(f"[Results] Evaluation Metrics: {metrics}")

    # 7. Visualize Attention Weights
    visualize_attention(model, tokenizer, "This movie was absolutely fantastic and brilliant!")

def visualize_attention(model, tokenizer, text):
    """
    Extracts and visualizes the attention weights for a specific input string.
    """
    print("\n[Analysis] Visualizing Attention Weights...")
    
    # Re-load model with attention outputs enabled
    inputs = tokenizer(text, return_tensors="pt", padding=True, truncation=True, max_length=128)
    
    model.config.output_attentions = True
    outputs = model(**inputs)
    
    # Get attentions from the last layer: [batch, heads, seq_len, seq_len]
    # We take the first batch and average across all heads
    last_layer_attention = outputs.attentions[-1][0].detach().cpu().numpy()
    avg_attention = np.mean(last_layer_attention, axis=0)

    # Get tokens for labeling axes
    tokens = tokenizer.convert_ids_to_tokens(inputs["input_ids"][0])

    # Plotting
    plt.figure(figsize=(10, 8))
    sns.heatmap(avg_attention, xticklabels=tokens, yticklabels=tokens, cmap="viridis")
    plt.title("BERT Last Layer Average Attention Heatmap")
    plt.xlabel("Key Tokens")
    plt.ylabel("Query Tokens")
    plt.xticks(rotation=45)
    plt.show()

if __name__ == "__main__":
    main()