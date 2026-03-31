import fitz  # PyMuPDF
import json
import os
import io
from PIL import Image

class SiemensPDFParser:
    def __init__(self, pdf_path, output_dir="extracted_assets"):
        self.pdf_path = pdf_path
        self.output_dir = output_dir
        self.doc = fitz.open(pdf_path)
        
        if not os.path.exists(self.output_dir):
            os.makedirs(self.output_dir)

    def extract_metadata(self):
        """Extracts standard PDF metadata."""
        return self.doc.metadata

    def extract_content(self):
        """Iterates through pages to extract text and images."""
        structured_data = {
            "filename": os.path.basename(self.pdf_path),
            "metadata": self.extract_metadata(),
            "pages": []
        }

        for page_num in range(len(self.doc)):
            page = self.doc[page_num]
            page_data = {
                "page_number": page_num + 1,
                "text": page.get_text("text"),
                "images": []
            }

            # Extract Images
            image_list = page.get_images(full=True)
            for img_index, img in enumerate(image_list):
                xref = img[0]
                base_image = self.doc.extract_image(xref)
                image_bytes = base_image["image"]
                image_ext = base_image["ext"]
                
                # Save image to disk
                img_filename = f"page{page_num+1}_img{img_index}.{image_ext}"
                img_path = os.path.join(self.output_dir, img_filename)
                
                with open(img_path, "wb") as f:
                    f.write(image_bytes)
                
                page_data["images"].append({
                    "id": img_index,
                    "path": img_path,
                    "format": image_ext
                })

            structured_data["pages"].append(page_data)

        return structured_data

    def save_to_json(self, data, output_file="output.json"):
        """Saves the structured dictionary to a JSON file."""
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        print(f"✅ Successfully parsed and saved to {output_file}")

# --- Execution ---
if __name__ == "__main__":
    # Example: Parsing a Siemens Technical Datasheet
    parser = SiemensPDFParser("technical_manual.pdf")
    data = parser.extract_content()
    parser.save_to_json(data, "manual_index.json")