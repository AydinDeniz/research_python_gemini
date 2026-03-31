import torch
import torch.nn as nn
import torch.optim as optim
import torchvision
import torchvision.datasets as datasets
import torchvision.transforms as transforms
from torch.utils.data import DataLoader
import matplotlib.pyplot as plt
import numpy as np
import os

# --- 1. Configuration and Hyperparameters ---
# Device configuration
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print(f"Using device: {device}")

# Hyperparameters
latent_dim = 100        # Dimension of the latent space (noise vector)
image_size = 28         # MNIST image size (28x28)
num_channels = 1        # Number of image channels (1 for grayscale MNIST)
batch_size = 128
num_epochs = 50
lr_g = 0.0002           # Learning rate for the generator
lr_d = 0.0002           # Learning rate for the discriminator
beta1 = 0.5             # Beta1 hyperparam for Adam optimizers

# Directory to save generated images
output_dir = 'generated_gan_samples'
os.makedirs(output_dir, exist_ok=True)

# --- 2. Data Loading and Preprocessing ---
# MNIST Dataset transformation:
# 1. Convert PIL Image to PyTorch Tensor
# 2. Normalize pixel values to range [-1, 1] (common for GANs with Tanh output)
transform = transforms.Compose([
    transforms.ToTensor(),
    transforms.Normalize((0.5,), (0.5,))
])

# Load MNIST dataset
train_dataset = datasets.MNIST(root='./data', train=True, download=True, transform=transform)
train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True)

# --- 3. Generator Model ---
class Generator(nn.Module):
    def __init__(self, latent_dim, image_size, num_channels):
        super(Generator, self).__init__()
        self.image_dim = image_size * image_size * num_channels
        self.main = nn.Sequential(
            # Input: latent_dim (noise vector)
            nn.Linear(latent_dim, 256),
            nn.LeakyReLU(0.2),
            nn.Linear(256, 512),
            nn.LeakyReLU(0.2),
            nn.Linear(512, 1024),
            nn.LeakyReLU(0.2),
            nn.Linear(1024, self.image_dim),
            nn.Tanh() # Output pixel values in [-1, 1]
        )

    def forward(self, input):
        return self.main(input).view(-1, num_channels, image_size, image_size) # Reshape to image dimensions

# --- 4. Discriminator Model ---
class Discriminator(nn.Module):
    def __init__(self, image_size, num_channels):
        super(Discriminator, self).__init__()
        self.image_dim = image_size * image_size * num_channels
        self.main = nn.Sequential(
            # Input: image_dim (flattened image)
            nn.Linear(self.image_dim, 1024),
            nn.LeakyReLU(0.2),
            nn.Dropout(0.3),
            nn.Linear(1024, 512),
            nn.LeakyReLU(0.2),
            nn.Dropout(0.3),
            nn.Linear(512, 256),
            nn.LeakyReLU(0.2),
            nn.Dropout(0.3),
            nn.Linear(256, 1),
            nn.Sigmoid() # Output probability (real or fake)
        )

    def forward(self, input):
        return self.main(input.view(-1, self.image_dim)) # Flatten image and pass through network

# --- 5. Model Initialization, Loss, and Optimizers ---
generator = Generator(latent_dim, image_size, num_channels).to(device)
discriminator = Discriminator(image_size, num_channels).to(device)

# Binary Cross Entropy loss function
criterion = nn.BCELoss()

# Optimizers for G and D
optimizer_g = optim.Adam(generator.parameters(), lr=lr_g, betas=(beta1, 0.999))
optimizer_d = optim.Adam(discriminator.parameters(), lr=lr_d, betas=(beta1, 0.999))

# Fixed noise for visualization of generator's progress
fixed_noise = torch.randn(64, latent_dim, device=device) # 64 samples for a grid

# --- 6. Training Loop ---
g_losses = []
d_losses = []
img_list = [] # To store generated images for GIF or final visualization

print("Starting GAN training...")
for epoch in range(num_epochs):
    for i, (real_images, _) in enumerate(train_loader):
        batch_size_actual = real_images.size(0)
        
        # --- Train Discriminator ---
        discriminator.zero_grad()
        
        # 1. Train with real images
        real_images = real_images.to(device)
        label_real = torch.full((batch_size_actual, 1), 1.0, device=device) # Labels for real images are 1
        
        output_real = discriminator(real_images)
        err_d_real = criterion(output_real, label_real)
        err_d_real.backward() # Calculate gradients for D on real images
        D_x = output_real.mean().item() # Discriminator's average output for real images

        # 2. Train with fake images
        noise = torch.randn(batch_size_actual, latent_dim, device=device)
        fake_images = generator(noise)
        label_fake = torch.full((batch_size_actual, 1), 0.0, device=device) # Labels for fake images are 0
        
        # Detach fake_images from generator's graph to only update D
        output_fake = discriminator(fake_images.detach())
        err_d_fake = criterion(output_fake, label_fake)
        err_d_fake.backward() # Calculate gradients for D on fake images
        D_G_z1 = output_fake.mean().item() # Discriminator's average output for fake images (before G update)
        
        # Combine D losses and update D
        err_d = err_d_real + err_d_fake
        optimizer_d.step()

        # --- Train Generator ---
        generator.zero_grad()
        
        # Generate new fake images (important to generate new ones or use old ones without detach)
        noise = torch.randn(batch_size_actual, latent_dim, device=device)
        fake_images = generator(noise)
        
        # Generator wants Discriminator to classify fakes as real (labels are 1)
        label_g = torch.full((batch_size_actual, 1), 1.0, device=device)
        output_g = discriminator(fake_images)
        err_g = criterion(output_g, label_g)
        err_g.backward() # Calculate gradients for G
        D_G_z2 = output_g.mean().item() # Discriminator's average output for fake images (after G update)
        
        optimizer_g.step()

        # --- Logging and Progress ---
        if i % 100 == 0:
            print(f"Epoch [{epoch}/{num_epochs}] Batch [{i}/{len(train_loader)}]\t"
                  f"Loss_D: {err_d.item():.4f}\tLoss_G: {err_g.item():.4f}\t"
                  f"D(x): {D_x:.4f}\tD(G(z)): {D_G_z1:.4f} / {D_G_z2:.4f}")

        g_losses.append(err_g.item())
        d_losses.append(err_d.item())

    # --- Evaluation and Visualization ---
    # Generate images from fixed noise to observe progress
    generator.eval() # Set generator to evaluation mode
    with torch.no_grad():
        generated_samples = generator(fixed_noise).cpu().detach()
        # Denormalize images from [-1, 1] to [0, 1] for plotting
        generated_samples = (generated_samples + 1) / 2 
        img_list.append(torchvision.utils.make_grid(generated_samples, padding=2, normalize=True))
        
        # Save sample images
        torchvision.utils.save_image(generated_samples, 
                                     os.path.join(output_dir, f'epoch_{epoch:03d}.png'), 
                                     nrow=8, normalize=True)
    generator.train() # Set generator back to training mode

print("Training finished.")

# --- 7. Evaluation Metrics and Plotting ---

# Plot training losses
plt.figure(figsize=(10, 5))
plt.title("Generator and Discriminator Loss During Training")
plt.plot(g_losses, label="G")
plt.plot(d_losses, label="D")
plt.xlabel("Iterations")
plt.ylabel("Loss")
plt.legend()
plt.grid(True)
plt.show()

# Plot some generated samples from the last epoch
print(f"Displaying final generated samples from epoch {num_epochs-1}...")
plt.figure(figsize=(8, 8))
plt.axis("off")
plt.title("Generated Samples (Last Epoch)")
plt.imshow(np.transpose(img_list[-1], (1, 2, 0)))
plt.show()

# You can also display a grid of real images for comparison
real_batch = next(iter(train_loader))
plt.figure(figsize=(8,8))
plt.axis("off")
plt.title("Real Training Images")
plt.imshow(np.transpose(torchvision.utils.make_grid(real_batch[0].to(device)[:64], padding=5, normalize=True).cpu(),(1,2,0)))
plt.show()

# --- Evaluation with RMSE (Conceptual for GANs) ---
# RMSE is not a standard metric for GANs because the goal is not to predict
# the next value in a sequence, but to generate new, realistic samples.
# However, if we were to conceptually apply it to the pixel values of images,
# comparing generated images to real images directly via RMSE is generally
# not done as it doesn't capture the 'realism' or 'diversity' well.
# For example, a generated image that looks very real but is slightly shifted
# from a real image could have a high RMSE.
#
# Common GAN evaluation metrics include:
# - Inception Score (IS)
# - Frechet Inception Distance (FID)
# - Perceptual Path Length (PPL)
# These require pre-trained image classification models (like InceptionNet)
# and are more complex to implement from scratch.
#
# For this basic example, we rely on visual inspection of the generated images
# and the stability of the loss curves.
#
# If we were forced to calculate an RMSE-like metric for a single generated image
# against a single real image (which is not how GANs are evaluated), it would look like:
#
# Example: Calculate RMSE between a generated image and a random real image
# (This is purely illustrative and not a standard GAN evaluation)
#
# real_sample = real_images[0].cpu().numpy() # Take one real image from the last batch
# generated_sample = generated_samples[0].cpu().numpy() # Take one generated image
#
# # Ensure both are 2D for RMSE calculation if they are 1-channel images
# if real_sample.shape[0] == 1: # If it's (1, H, W)
#     real_sample = real_sample.squeeze(0)
#     generated_sample = generated_sample.squeeze(0)
#
# rmse_val = np.sqrt(np.mean((real_sample - generated_sample)**2))
# print(f"\nIllustrative RMSE between one real and one generated image: {rmse_val:.4f}")
#
# This RMSE value doesn't tell us much about the overall quality of the GAN.
# Visual inspection is key for basic GANs.