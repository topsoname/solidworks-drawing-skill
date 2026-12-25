export const imageLimit=6;
export const perImage=8*1024*1024;
export const totalBytes=24*1024*1024;
export const maxPixels=32000000;
export const acceptedTypes=['image/png','image/jpeg','image/webp'];
export const imageHint='PNG、JPG、WebP，最多 '+imageLimit+' 张，单张 '+(perImage/1048576)+' MB，合计 '+(totalBytes/1048576)+' MB';
export const inboxPageSize=20;
