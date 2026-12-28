package io.github.juhjuhx.mnemedock.internalqa;

import android.app.Activity;
import android.content.Intent;
import android.hardware.Camera;
import android.os.Bundle;
import android.view.*;
import android.widget.Toast;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;

@SuppressWarnings("deprecation")
public final class Scan extends Activity implements SurfaceHolder.Callback {
    private Camera camera;
    private SurfaceHolder surface;
    private static final String CAMERA=android.Manifest.permission.CAMERA;
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        SurfaceView preview=new SurfaceView(this);
        preview.getHolder().addCallback(this);
        setContentView(preview);
        if(checkSelfPermission(CAMERA)!=0)requestPermissions(new String[]{CAMERA},1);
    }
    @Override public void onRequestPermissionsResult(int r,String[] names,int[] grants){
        super.onRequestPermissionsResult(r,names,grants);
        if(grants.length==0 || grants[0]!=0){
            Toast.makeText(this,"需允許使用相機才能掃碼",Toast.LENGTH_LONG).show();
            finish();
        }
        else start();
    }
    @Override public void surfaceCreated(SurfaceHolder s){surface=s;start();}
    @Override public void surfaceChanged(SurfaceHolder s,int fmt,int w,int h){}
    @Override public void surfaceDestroyed(SurfaceHolder s){surface=null;stop();}
    @Override public void onResume(){super.onResume();start();}
    @Override public void onPause(){stop();super.onPause();}
    private void stop(){
        if(camera!=null){camera.setPreviewCallback(null);camera.stopPreview();camera.release();camera=null;}
    }
    private void start(){
        if(camera!=null || surface==null || checkSelfPermission(CAMERA)!=0)return;
        try {
            camera=Camera.open();
            Camera.Parameters params=camera.getParameters();
            if(params.getSupportedFocusModes().contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            camera.setParameters(params);
            camera.setDisplayOrientation(90);
            camera.setPreviewDisplay(surface);
            Camera.Size size=params.getPreviewSize();
            camera.setPreviewCallback((bytes,cam)->{
                if(camera!=cam || bytes==null || isFinishing())return;
                try {
                    LuminanceSource src=new PlanarYUVLuminanceSource(bytes,size.width,size.height,0,0,size.width,size.height,false);
                    java.util.Map<DecodeHintType,Object> hints=new java.util.EnumMap<>(DecodeHintType.class);
                    hints.put(DecodeHintType.TRY_HARDER,Boolean.TRUE);
                    String qr=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(src)),hints).getText();
                    if(qr.matches("MD[12]:[a-f0-9]{64}:[a-f0-9]{48}")){
                        setResult(RESULT_OK,new Intent().putExtra("qr",qr));
                        finish();
                    }
                } catch(ReaderException ignored){}
            });
            camera.startPreview();
        } catch(Exception ex){
            Toast.makeText(this,"相機不可用",Toast.LENGTH_LONG).show();
            finish();
        }
    }
}
