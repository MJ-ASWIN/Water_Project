import os
os.environ["OPENCV_LOG_LEVEL"] = "SILENT"
import cv2

found = []
for backend_name, backend in (("DSHOW", cv2.CAP_DSHOW), ("MSMF", cv2.CAP_MSMF)):
    for i in range(4):
        cap = cv2.VideoCapture(i, backend)
        ok, frame = (False, None)
        if cap.isOpened():
            ok, frame = cap.read()
        cap.release()
        if ok:
            found.append((backend_name, i, frame.shape[1], frame.shape[0]))

print("\nWorking cameras:")
for b, i, w, h in found:
    print(f"  index {i}  backend {b}  {w}x{h}")
if not found:
    print("  none found")

# show one picture per working DSHOW index so you can see which is which
for b, i, w, h in found:
    if b == "DSHOW":
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        ok, frame = cap.read()
        cap.release()
        if ok:
            cv2.imshow(f"index {i}  (press any key)", frame)
            cv2.waitKey(0)
            cv2.destroyAllWindows()