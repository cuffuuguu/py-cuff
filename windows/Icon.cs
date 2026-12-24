using System;
using System.IO;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;

class IconBuilder {
    static byte[] LayerIcon(int size) {
        using (var b = new Bitmap(size, size))
        using (var g = Graphics.FromImage(b))
        using (var stream = new MemoryStream()) {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.ScaleTransform(size/64f, size/64f);
            var border = new GraphicsPath();
            foreach (var p in new[] {new[]{1,1,180},new[]{37,1,270},new[]{37,37,0},new[]{1,37,90}})
                border.AddArc(p[0],p[1],26,26,p[2],90);
            border.CloseFigure();
            g.FillPath(new SolidBrush(Color.FromArgb(20,35,51)),border);
            int y = 39;
            foreach (var col in new[] {"#269e94","#38d7b3","#88f5d8"}) {
                g.FillPolygon(new SolidBrush(ColorTranslator.FromHtml(col)),new[] {
                    new Point(10,y),new Point(32,y-11),new Point(54,y),
                    new Point(54,y+4),new Point(32,y+15),new Point(10,y+4)});
                y-=9;
            }
            g.DrawLines(new Pen(Color.FromArgb(20,55,61),3.6f),new[] {
                new Point(32,16),new Point(23,21),new Point(32,26),new Point(42,21)});
            b.Save(stream,ImageFormat.Png);
            return stream.ToArray();
        }
    }
    static void Main() {
        int[] sizes={16,24,32,48,64,128,256};
        using(var w=new BinaryWriter(File.Create("app.ico"))) {
            w.Write((short)0);w.Write((short)1);w.Write((short)sizes.Length);
            int offset=6+sizes.Length*16;
            var images=Array.ConvertAll(sizes,LayerIcon);
            for(int i=0;i<sizes.Length;i++) {
                w.Write((byte)sizes[i]);w.Write((byte)sizes[i]);w.Write((short)0);
                w.Write((short)1);w.Write((short)32);w.Write(images[i].Length);w.Write(offset);
                offset+=images[i].Length;
            }
            foreach(var img in images) w.Write(img);
        }
    }
}
