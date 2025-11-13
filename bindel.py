#!/usr/bin/env python3
import os
import sys
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pandas as pd
import time

def find_bam_files(base_dir):
    bam_files = []
    for root, dirs, files in os.walk(base_dir):
        for file in files:
            if file.endswith('.sorted.bam'):
                full_path = os.path.join(root, file)
                sample_id = Path(file).stem.replace('.sorted', '')
                parent_dir = os.path.basename(root)
                if parent_dir == sample_id:
                    bam_files.append(full_path)
    return bam_files

def process_single_bam(args):
    bam_file, reference_file, output_dir = args
    sample_name = Path(bam_file).stem.replace('.sorted', '')
    sample_output = os.path.join(output_dir, f"{sample_name}.txt")

    r_script = f"library(BinDel); BinDel::infer_normality('{bam_file}', '{reference_file}', output_file_path='{sample_output}')"

    try:
        print(f"Processing {sample_name}...")
        result = subprocess.run(['Rscript', '-e', r_script],
                              capture_output=True,
                              timeout=10800,
                              text=True)

        if result.returncode != 0:
            print(f"R script failed for {sample_name}: {result.stderr}")
            return None

        time.sleep(2)

        if os.path.exists(sample_output) and os.path.getsize(sample_output) > 0:
            print(f"Successfully processed {sample_name}")
            return sample_output
        else:
            print(f"Output file missing or empty for {sample_name}")
            return None

    except subprocess.TimeoutExpired:
        print(f"Timeout processing {sample_name}")
        return None
    except Exception as e:
        print(f"Error processing {sample_name}: {e}")
        return None

def combine_files_md_prob_only(output_files, final_output):
    if not output_files:
        print("No output files to combine")
        return

    all_data = []
    successful_files = 0

    for file_path in output_files:
        if os.path.exists(file_path):
            try:
                df = pd.read_csv(file_path, sep='\t')
                if 'sample' in df.columns and 'subregion' in df.columns and 'md_prob' in df.columns:
                    subset_df = df[['sample', 'subregion', 'md_prob']].copy()
                    all_data.append(subset_df)
                    successful_files += 1
                else:
                    print(f"Required columns missing in {file_path}")
            except Exception as e:
                print(f"Error reading {file_path}: {e}")
                continue

    print(f"Successfully read {successful_files} files for combination")

    if all_data:
        try:
            combined_df = pd.concat(all_data, ignore_index=True)
            pivot_df = combined_df.pivot(index='sample', columns='subregion', values='md_prob')
            pivot_df.reset_index(inplace=True)
            pivot_df.to_csv(final_output, sep='\t', index=False)
            print(f"Combined results saved to {final_output}")
        except Exception as e:
            print(f"Error combining data: {e}")
    else:
        print("No valid data to combine")

def main():
    if len(sys.argv) != 5:
        print("Usage: python script.py <bam_directory> <reference_file> <output_file> <max_parallel>")
        sys.exit(1)

    bam_dir = sys.argv[1]
    reference_file = sys.argv[2]
    final_output = sys.argv[3]
    max_parallel = int(sys.argv[4])

    output_dir = os.path.dirname(final_output)
    if not output_dir:
        output_dir = "."

    os.makedirs(output_dir, exist_ok=True)

    bam_files = find_bam_files(bam_dir)
    if not bam_files:
        print("No valid BAM files found")
        sys.exit(1)

    print(f"Found {len(bam_files)} BAM files")

    args_list = [(bam, reference_file, output_dir) for bam in bam_files]

    output_files = []
    with ProcessPoolExecutor(max_workers=max_parallel) as executor:
        results = list(executor.map(process_single_bam, args_list))
        for result in results:
            if result:
                output_files.append(result)

    print(f"Successfully processed {len(output_files)} out of {len(bam_files)} samples")

    combine_files_md_prob_only(output_files, final_output)

    for file_path in output_files:
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except:
                pass

    print(f"Processing complete. Final results in {final_output}")

if __name__ == "__main__":
    main()
