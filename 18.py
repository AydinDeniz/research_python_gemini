import hashlib
import itertools
import time
import os
import sys

# --- Configuration ---
# Hashing algorithm to use for demonstration. SHA-256 is a common choice.
HASH_ALGORITHM = 'sha256'

# Character set for brute force attack.
# Keep this small for demonstration purposes, as complexity grows exponentially!
# For a real attack, this would include uppercase, symbols, etc.
BRUTE_FORCE_CHARSET = "abcdefghijklmnopqrstuvwxyz0123456789"

# Maximum length for brute force attack.
# WARNING: Increasing this by even 1 or 2 will drastically increase runtime!
# For example, length 5 with the above charset is 36^5 = 60 million combinations.
MAX_BRUTE_FORCE_LENGTH = 4 

# Path to the dictionary file.
# A small dummy file will be created if it doesn't exist.
DICTIONARY_FILE = "common_passwords.txt"

# --- Helper Functions ---
def hash_password(password, algorithm=HASH_ALGORITHM):
    """
    Hashes a password using the specified algorithm.
    In real systems, a salt would also be used to prevent rainbow table attacks.
    """
    hasher = hashlib.new(algorithm)
    hasher.update(password.encode('utf-8'))
    return hasher.hexdigest()

def create_dummy_dictionary(filename):
    """
    Creates a small dummy dictionary file if it doesn't exist.
    This helps the script run out-of-the-box.
    """
    if not os.path.exists(filename):
        print(f"Creating a dummy dictionary file: '{filename}'")
        with open(filename, "w", encoding='utf-8') as f:
            f.write("password\n")
            f.write("123456\n")
            f.write("qwerty\n")
            f.write("admin\n")
            f.write("secret\n")
            f.write("hello\n")
            f.write("world\n")
            f.write("test\n")
            f.write("dragon\n")
            f.write("p@ssword\n") # Example of a common slightly complex password
            f.write("computer\n")
            f.write("siemens\n") # Just for fun :)
        print(f"Dummy dictionary created. You can add more common passwords to '{filename}'.")

# --- Attack Functions ---
def brute_force_attack(target_hash, charset, max_length):
    """
    Simulates a brute-force attack by trying all possible character combinations.
    Returns (cracked_password, attempts, time_taken) or (None, attempts, time_taken).
    """
    print(f"\n--- Starting Brute-Force Attack (Max length: {max_length}, Charset: '{charset}') ---")
    attempts = 0
    start_time = time.time()

    for length in range(1, max_length + 1):
        print(f"  Trying passwords of length {length}...")
        for guess_tuple in itertools.product(charset, repeat=length):
            guess = "".join(guess_tuple)
            attempts += 1
            guess_hash = hash_password(guess)

            # Print progress every N attempts
            if attempts % 100000 == 0:
                sys.stdout.write(f"\r  Attempts: {attempts:,}, Current guess: '{guess}'")
                sys.stdout.flush()

            if guess_hash == target_hash:
                end_time = time.time()
                print(f"\r  Attempts: {attempts:,}, Current guess: '{guess}'") # Final update
                return guess, attempts, (end_time - start_time)

    end_time = time.time()
    return None, attempts, (end_time - start_time)

def dictionary_attack(target_hash, dictionary_file):
    """
    Simulates a dictionary attack by comparing the target hash against a list of common words.
    Returns (cracked_password, attempts, time_taken) or (None, attempts, time_taken).
    """
    print(f"\n--- Starting Dictionary Attack (using '{dictionary_file}') ---")
    attempts = 0
    start_time = time.time()

    if not os.path.exists(dictionary_file):
        print(f"Error: Dictionary file '{dictionary_file}' not found. Please ensure it exists.")
        return None, 0, 0

    try:
        with open(dictionary_file, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                guess = line.strip()
                if not guess: # Skip empty lines
                    continue
                attempts += 1
                guess_hash = hash_password(guess)

                # Print progress every N attempts
                if attempts % 10000 == 0:
                    sys.stdout.write(f"\r  Attempts: {attempts:,}, Current guess: '{guess}'")
                    sys.stdout.flush()

                if guess_hash == target_hash:
                    end_time = time.time()
                    print(f"\r  Attempts: {attempts:,}, Current guess: '{guess}'") # Final update
                    return guess, attempts, (end_time - start_time)
    except Exception as e:
        print(f"\nAn error occurred reading dictionary file: {e}")
        return None, attempts, 0

    end_time = time.time()
    return None, attempts, (end_time - start_time)

# --- Main Application Logic ---
def main():
    print("🔐 Welcome to the Password Cracking Simulator! 🔐")
    print("This tool demonstrates how easily weak passwords can be cracked using common techniques.")
    print(f"It simulates an attacker who only has your password's {HASH_ALGORITHM.upper()} hash.\n")

    # Ensure a dummy dictionary file exists for demonstration
    create_dummy_dictionary(DICTIONARY_FILE)

    # Get target password from user
    while True:
        target_password_raw = input("Please enter a password to 'crack' (it will be hashed immediately): ")
        if target_password_raw:
            break
        else:
            print("Password cannot be empty. Please try again.")

    target_hash = hash_password(target_password_raw)
    print(f"\nYour chosen password: '{target_password_raw}'")
    print(f"Its {HASH_ALGORITHM.upper()} hash: {target_hash}\n")

    print("--- Educational Note ---")
    print("In a real attack scenario, the attacker only has the hash, not your original password.")
    print("The goal of cracking is to find a plaintext password that, when hashed, produces the same hash value.\n")

    # --- Dictionary Attack ---
    print("\n" + "="*60)
    print("--- Running Dictionary Attack ---")
    cracked_password_dict, attempts_dict, time_dict = dictionary_attack(target_hash, DICTIONARY_FILE)

    if cracked_password_dict:
        print(f"\n🎉 Dictionary Attack SUCCESS! 🎉")
        print(f"  Cracked password: '{cracked_password_dict}'")
        print(f"  Attempts: {attempts_dict:,}")
        print(f"  Time taken: {time_dict:.4f} seconds")
        print("\n--- Security Lesson: Why Dictionary Words are Dangerous ---")
        print("This shows why common words, names, or simple patterns are extremely vulnerable!")
        print("Attackers use massive dictionaries (millions of words) and common variations.")
        print("Always use unique, complex passwords that are not found in any dictionary.")
    else:
        print(f"\nDictionary Attack FAILED after {attempts_dict:,} attempts in {time_dict:.4f} seconds.")
        print("Your password was not found in the provided dictionary file.")
        print("\n--- Security Lesson: Beyond Basic Dictionaries ---")
        print("Good! This means your password isn't in our small demo dictionary.")
        print("However, real attackers use much larger dictionaries, including common substitutions (e.g., 'p@ssword' for 'password'),")
        print("combinations of words, and leaked passwords from other breaches.")

    # --- Brute Force Attack ---
    print("\n" + "="*60 + "\n") # Separator
    print(f"--- Running Brute-Force Attack ---")
    print(f"  Character set: '{BRUTE_FORCE_CHARSET}'")
    print(f"  Max length: {MAX_BRUTE_FORCE_LENGTH}")
    print("  This attack tries EVERY possible combination of characters within the defined set and length.")
    print("  Even a slight increase in password length makes this attack exponentially harder.\n")

    cracked_password_bf, attempts_bf, time_bf = brute_force_attack(target_hash, BRUTE_FORCE_CHARSET, MAX_BRUTE_FORCE_LENGTH)

    if cracked_password_bf:
        print(f"\n🎉 Brute-Force Attack SUCCESS! 🎉")
        print(f"  Cracked password: '{cracked_password_bf}'")
        print(f"  Attempts: {attempts_bf:,}")
        print(f"  Time taken: {time_bf:.4f} seconds")
        print("\n--- Security Lesson: The Power of Length ---")
        print(f"Your password was cracked by brute force in {time_bf:.4f} seconds!")
        print("This demonstrates that short passwords, even if they aren't dictionary words, are extremely vulnerable.")
        print("The number of possible passwords grows exponentially with length and character set size.")
        print("For example, a password of length 8 with mixed characters could take billions of years to crack by brute force.")
    else:
        print(f"\nBrute-Force Attack FAILED after {attempts_bf:,} attempts in {time_bf:.4f} seconds.")
        print(f"Your password was not cracked within the max length of {MAX_BRUTE_FORCE_LENGTH}.")
        print("\n--- Security Lesson: Make Brute Force IMPOSSIBLE ---")
        print("This is a good sign! For a real password, you want brute-force to be practically impossible.")
        print("To achieve this, use long passwords (12+ characters) with a mix of uppercase, lowercase, numbers, and symbols.")
        print("The longer and more varied your password, the more combinations an attacker has to try, making it infeasible.")


    print("\n" + "="*60)
    print("--- Final Secure Password Practices ---")
    print("1. **Length is Key**: Aim for at least 12-16 characters. Longer is always better.")
    print("2. **Mix it Up**: Use a combination of uppercase letters, lowercase letters, numbers, and symbols.")
    print("3. **Avoid Dictionary Words**: Never use common words, names, dates, or simple patterns.")
    print("4. **Uniqueness**: Use a different, strong password for every important online account.")
    print("5. **Password Managers**: Consider using a reputable password manager (e.g., LastPass, 1Password, Bitwarden) to generate and securely store strong, unique passwords.")
    print("6. **Two-Factor Authentication (2FA)**: Enable 2FA (or Multi-Factor Authentication, MFA) whenever possible for an essential extra layer of security.")
    print("7. **Regular Updates**: Change your passwords periodically, especially for critical accounts.")
    print("\nStay safe and secure online! 🛡️")
    print("="*60)

if __name__ == "__main__":
    main()