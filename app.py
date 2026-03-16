import os
import io
import base64
import json
from flask import Flask, render_template, request, jsonify
from PIL import Image, ImageEnhance

app = Flask(__name__)

SUPPORTED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.tiff', '.tif', '.bmp', '.webp'}


def is_image_file(filename):
    return os.path.splitext(filename.lower())[1] in SUPPORTED_EXTENSIONS


def get_output_dir(input_dir):
    """產生輸出資料夾路徑：原資料夾名稱 + _adjusted"""
    parent = os.path.dirname(input_dir)
    base = os.path.basename(input_dir.rstrip(os.sep))
    return os.path.join(parent, f"{base}_adjusted")


def adjust_brightness(image, factor):
    """調整影像亮度，factor > 1 調亮, < 1 調暗"""
    enhancer = ImageEnhance.Brightness(image)
    return enhancer.enhance(factor)


def image_to_base64(image, format='JPEG', quality=85):
    """將 PIL Image 轉為 base64 字串"""
    buffer = io.BytesIO()
    if image.mode == 'RGBA' and format == 'JPEG':
        image = image.convert('RGB')
    image.save(buffer, format=format, quality=quality)
    return base64.b64encode(buffer.getvalue()).decode('utf-8')


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/browse', methods=['POST'])
def browse():
    """列出資料夾中的圖片檔案"""
    data = request.get_json()
    folder_path = data.get('path', '').strip()

    if not folder_path or not os.path.isdir(folder_path):
        return jsonify({'error': '無效的資料夾路徑'}), 400

    files = []
    for f in sorted(os.listdir(folder_path)):
        if is_image_file(f):
            full_path = os.path.join(folder_path, f)
            size = os.path.getsize(full_path)
            files.append({
                'name': f,
                'size': size,
                'size_display': f"{size / 1024 / 1024:.1f} MB" if size > 1024 * 1024 else f"{size / 1024:.0f} KB"
            })

    return jsonify({
        'path': folder_path,
        'count': len(files),
        'files': files
    })


@app.route('/api/preview', methods=['POST'])
def preview():
    """預覽單張照片的亮度調整效果"""
    data = request.get_json()
    folder_path = data.get('path', '').strip()
    filename = data.get('filename', '')
    factor = float(data.get('factor', 1.5))

    filepath = os.path.join(folder_path, filename)
    if not os.path.isfile(filepath):
        return jsonify({'error': '找不到檔案'}), 404

    img = Image.open(filepath)
    # 產生縮圖以加速預覽
    img.thumbnail((600, 600), Image.LANCZOS)

    original_b64 = image_to_base64(img)
    adjusted = adjust_brightness(img, factor)
    adjusted_b64 = image_to_base64(adjusted)

    return jsonify({
        'original': original_b64,
        'adjusted': adjusted_b64
    })


@app.route('/api/thumbnail', methods=['POST'])
def thumbnail():
    """產生小縮圖供檔案列表顯示"""
    data = request.get_json()
    folder_path = data.get('path', '').strip()
    filename = data.get('filename', '')

    filepath = os.path.join(folder_path, filename)
    if not os.path.isfile(filepath):
        return jsonify({'error': '找不到檔案'}), 404

    img = Image.open(filepath)
    img.thumbnail((200, 200), Image.LANCZOS)
    thumb_b64 = image_to_base64(img)

    return jsonify({'thumbnail': thumb_b64})


@app.route('/api/process', methods=['POST'])
def process():
    """批次處理所有照片的亮度"""
    data = request.get_json()
    folder_path = data.get('path', '').strip()
    factor = float(data.get('factor', 1.5))

    if not folder_path or not os.path.isdir(folder_path):
        return jsonify({'error': '無效的資料夾路徑'}), 400

    output_dir = get_output_dir(folder_path)
    os.makedirs(output_dir, exist_ok=True)

    files = [f for f in sorted(os.listdir(folder_path)) if is_image_file(f)]
    total = len(files)
    results = []

    for i, filename in enumerate(files):
        try:
            filepath = os.path.join(folder_path, filename)
            img = Image.open(filepath)

            # 保留 EXIF 資料
            exif_data = None
            if hasattr(img, 'info') and 'exif' in img.info:
                exif_data = img.info['exif']

            adjusted = adjust_brightness(img, factor)

            # 儲存時保留 EXIF
            output_path = os.path.join(output_dir, filename)
            save_kwargs = {'quality': 95}
            if exif_data:
                save_kwargs['exif'] = exif_data

            if adjusted.mode == 'RGBA':
                ext = os.path.splitext(filename.lower())[1]
                if ext in ('.jpg', '.jpeg'):
                    adjusted = adjusted.convert('RGB')

            adjusted.save(output_path, **save_kwargs)

            results.append({
                'filename': filename,
                'status': 'success',
                'index': i + 1
            })
        except Exception as e:
            results.append({
                'filename': filename,
                'status': 'error',
                'error': str(e),
                'index': i + 1
            })

    success_count = sum(1 for r in results if r['status'] == 'success')
    error_count = sum(1 for r in results if r['status'] == 'error')

    return jsonify({
        'output_dir': output_dir,
        'total': total,
        'success': success_count,
        'errors': error_count,
        'results': results
    })


if __name__ == '__main__':
    app.run(debug=True, port=5000)
