"""Repeatable synthetic core benchmark (not a Windows UI benchmark)."""
import argparse,json,time,tempfile,tracemalloc
from pathlib import Path
from pypdf import PdfWriter,PdfReader
from pdf_core import extract

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',default='benchmark_pdf.json');a=p.parse_args();results=[]
    with tempfile.TemporaryDirectory() as d:
        for n in (500,1000,2000):
            src=Path(d)/f'{n}.pdf';out=Path(d)/'extract.pdf';w=PdfWriter()
            for _ in range(n):w.add_blank_page(width=595,height=842)
            with src.open('wb') as f:w.write(f)
            w.close();tracemalloc.start();start=time.perf_counter();extract(str(src),[0,n//2,n-1],str(out));seconds=time.perf_counter()-start;_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
            results.append({'pages':n,'seconds':round(seconds,4),'python_peak_mib':round(peak/1048576,3),'output_pages':len(PdfReader(out).pages),'source_bytes':src.stat().st_size})
    Path(a.output).write_text(json.dumps(results,indent=2),encoding='utf-8');print(json.dumps(results,indent=2))
if __name__=='__main__':main()
