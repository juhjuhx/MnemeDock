package io.github.juhjuhx.mnemedock.internalqa;

import android.app.Activity;
import android.content.*;
import android.net.Uri;
import android.text.*;
import android.widget.*;
import java.io.*;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import org.json.*;

/** Edits remain in memory. Only an explicit save or submit can leave the editor. */
final class Capture {
    static final int PICK=72;
    private static final int LIMIT=12000;
    private static final String[] KINDS={"note","plan","writing","research","review","task"};
    private static final String[] NAMES={"想法筆記","AI 計畫","文件草稿","網路研究","GitHub PR 審查","其他任務"};
    private final Phone phone;
    private final EditText title,body;
    private final Spinner kind;
    private final String id;
    private boolean reading;

    Capture(Phone phone, LinearLayout box, String shared) {
        this(phone, box, shared, null);
    }

    Capture(Phone phone, LinearLayout box, String shared, Draft draft) {
        this.phone=phone;
        id=draft==null ? UUID.randomUUID().toString().replace("-","") : draft.id;
        title=field("標題（選填）",100,1);
        body=field("想法或任務",LIMIT,4);
        kind=new Spinner(phone);
        kind.setContentDescription("任務類型");
        kind.setAdapter(new ArrayAdapter<>(phone,android.R.layout.simple_spinner_dropdown_item,NAMES));
        box.addView(kind);
        box.addView(title);
        box.addView(body);
        if(draft!=null) {
            title.setText(draft.title);
            body.setText(draft.body);
            kind.setSelection(draft.kind);
        } else if(shared!=null) {
            append(shared);
        }
        phone.button("儲存草稿",()->save(false));
        phone.button("送交主機批准",()->save(true));
        phone.button("貼上文字",this::paste);
        phone.button("附加文字檔",this::attach);
        phone.button("取消編輯",phone::cancelEdit);
        phone.text("內容最多 12,000 字。文字檔會加入正文。研究請填搜尋字串，PR 審查請貼公開 PR 網址。",15);
    }

    private EditText field(String name,int length,int lines) {
        EditText field=new EditText(phone);
        field.setHint(name);
        field.setContentDescription(name);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS |
                (lines==1 ? 0 : InputType.TYPE_TEXT_FLAG_MULTI_LINE));
        field.setMinLines(lines);
        field.setMaxLines(lines);
        field.setFilters(new InputFilter[]{new InputFilter.LengthFilter(length)});
        field.setSaveEnabled(false);
        field.setImportantForAutofill(android.view.View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        return field;
    }

    private void save(boolean submit) {
        if(reading) { warn("請稍候，正在讀取附件"); return; }
        String value=body.getText().toString().trim();
        if(value.isEmpty()) { body.setError("請先輸入內容"); return; }
        String name=title.getText().toString().trim();
        if(name.isEmpty()) {
            String first=value.split("\n",2)[0];
            name=first.substring(0,first.offsetByCodePoints(0,Math.min(40,first.codePointCount(0,first.length()))));
        }
        try {
            phone.capture(new JSONObject().put("id",id).put("kind",KINDS[kind.getSelectedItemPosition()])
                    .put("title",name).put("body",value).put("submit",submit));
        } catch(JSONException e) { warn("請檢查文字格式"); }
    }

    private void warn(String msg) { Toast.makeText(phone,msg,Toast.LENGTH_LONG).show(); }

    private void append(String value) {
        if(value==null || value.trim().isEmpty()) { warn("沒有可加入的文字"); return; }
        String addition=(body.length()==0?"":"\n")+value;
        if(body.length()+addition.length()>LIMIT) { warn("內容超過 12,000 字，未加入"); return; }
        body.append(addition);
    }

    private void paste() {
        android.content.ClipboardManager clipboard=phone.getSystemService(android.content.ClipboardManager.class);
        ClipData data=clipboard.getPrimaryClip();
        CharSequence text=data==null || data.getItemCount()==0 ? null : data.getItemAt(0).getText();
        append(text==null?null:text.toString());
    }

    private void attach() {
        if(reading)return;
        Intent pick=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType("text/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try { phone.startActivityForResult(pick,PICK); }
        catch(ActivityNotFoundException e) { warn("找不到系統選檔器"); }
    }

    void selected(int result,Intent data) {
        if(result!=Activity.RESULT_OK || data==null)return;
        Uri uri=data.getData();
        if(uri==null || !"content".equals(uri.getScheme()) || uri.getAuthority()==null ||
            phone.checkUriPermission(uri,android.os.Process.myPid(),android.os.Process.myUid(),
                Intent.FLAG_GRANT_READ_URI_PERMISSION)!=android.content.pm.PackageManager.PERMISSION_GRANTED) {
            warn("無法取得檔案讀取權限"); return;
        }
        reading=true;
        phone.execute(()->{
            try(InputStream in=phone.getContentResolver().openInputStream(uri);
                ByteArrayOutputStream out=new ByteArrayOutputStream()) {
                if(in==null)throw new IOException();
                byte[] buf=new byte[4096];
                for(int n;(n=in.read(buf))>0;){
                    if(out.size()+n>4*LIMIT)throw new IOException();
                    out.write(buf,0,n);
                }
                String text=StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(out.toByteArray())).toString();
                if(text.indexOf(0)>=0)throw new IOException();
                phone.runOnUiThread(()->{ reading=false; if(phone.editor==this)append(text); });
            } catch(Exception e) {
                phone.runOnUiThread(()->{ reading=false; if(phone.editor==this)warn("請選擇 48 KB 以內的 UTF-8 文字檔"); });
            }
        });
    }

    static final class Draft {
        final String id, title, body;
        final int kind;
        Draft(String id, String title, String body, int kind) {
            this.id=id; this.title=title; this.body=body; this.kind=kind;
        }
    }

    Draft snapshot() {
        return new Draft(id, title.getText().toString(), body.getText().toString(), kind.getSelectedItemPosition());
    }
}
