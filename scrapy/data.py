import kagglehub
import shutil
import os

# download dataset
src_path = kagglehub.dataset_download("cankatsrc/invoices")

# where you want it in your project
dest_path = os.path.join(os.getcwd(), "data", "invoices")

# create folder if it doesn't exist
os.makedirs(dest_path, exist_ok=True)

# copy everything
for item in os.listdir(src_path):
    s = os.path.join(src_path, item)
    d = os.path.join(dest_path, item)

    if os.path.isdir(s):
        shutil.copytree(s, d, dirs_exist_ok=True)
    else:
        shutil.copy2(s, d)

print("Dataset copied to:", dest_path)