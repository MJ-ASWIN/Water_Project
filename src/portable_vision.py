"""NumPy/SciPy/Pillow backend used when OpenCV is unavailable.

It implements the same appearance cues as the original detector, not an OpenCV
emulator. Pixel borders, interpolation and phase correlation can differ.
"""
import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageDraw

def blur_gray_bgr(frame,k):
    k=max(1,int(k))|1
    sigma=0.3*((k-1)*0.5-1)+0.8
    blur=frame.astype(np.float32) if k==1 else ndi.gaussian_filter(frame.astype(np.float32),sigma=(sigma,sigma,0),mode="reflect",radius=(k//2,k//2,0))
    v=blur.max(axis=2)
    s=np.zeros_like(v)
    np.divide(255*(v-blur.min(axis=2)),v,out=s,where=v>0)
    gray=blur[...,0]*0.114+blur[...,1]*0.587+blur[...,2]*0.299
    return s,v,gray

def local_std(gray,k):
    k=max(1,int(k))|1
    mean=ndi.uniform_filter(gray,size=k,mode="reflect")
    mean_sq=ndi.uniform_filter(gray*gray,size=k,mode="reflect")
    return np.sqrt(np.maximum(mean_sq-mean*mean,0))

def clean_mask(binary,roi,k,min_area):
    k=max(1,int(k))|1
    if k>1:
        y,x=np.ogrid[-k//2+1:k//2+1,-k//2+1:k//2+1]
        disk=x*x+y*y<=(k//2)**2
        binary=ndi.binary_opening(binary,structure=disk)
        binary=ndi.binary_closing(binary,structure=disk)
    binary=binary & roi
    labels,num=ndi.label(binary,structure=np.ones((3,3),bool))
    sizes=np.bincount(labels.ravel())
    keep=sizes>=max(1,min_area);keep[0]=False
    return keep[labels].astype(np.uint8)*255

def boundary(mask):
    binary=mask>0
    return ndi.binary_dilation(binary,structure=np.ones((3,3),bool)) & ~ndi.binary_erosion(binary,structure=np.ones((3,3),bool))

def overlay_bgr(frame,mask,roi):
    out=frame.astype(np.float32)
    out[mask>0]=out[mask>0]*0.64+np.array([255,120,0],dtype=np.float32)*0.36
    out[boundary(roi)]=[0,255,255]
    return np.clip(out,0,255).astype(np.uint8)

def polygon_mask(poly,w,h):
    im=Image.new("L",(w,h))
    if poly and len(poly)>=3:
        pts=[(min(w-1,max(0,round(x*w))),min(h-1,max(0,round(y*h)))) for x,y in poly]
        ImageDraw.Draw(im).polygon(pts,fill=255)
    return np.asarray(im).copy()

def reduced_gray(frame,scale):
    g=frame[...,0]*0.114+frame[...,1]*0.587+frame[...,2]*0.299
    return ndi.zoom(g,(scale,scale),order=1,prefilter=False).astype(np.float32)

def phase_shift(prev,curr):
    if prev.shape!=curr.shape or min(prev.shape)<3:return 0.,0.,0.
    if float(prev.std())<0.3 or float(curr.std())<0.3:return 0.,0.,0.
    window=np.outer(np.hanning(prev.shape[0]),np.hanning(prev.shape[1]))
    a=np.fft.fft2((prev-prev.mean())*window)
    b=np.fft.fft2((curr-curr.mean())*window)
    cross=b*np.conjugate(a)
    cross/=np.maximum(np.abs(cross),1e-8)
    corr=np.fft.ifft2(cross).real
    iy,ix=np.unravel_index(np.argmax(corr),corr.shape)
    dx=float(ix if ix<=corr.shape[1]//2 else ix-corr.shape[1])
    dy=float(iy if iy<=corr.shape[0]//2 else iy-corr.shape[0])
    response=float(max(0.,corr[iy,ix]))
    return dx,dy,response

