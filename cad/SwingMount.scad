// Waveshare OV9281 1MP USB (A), factory white back retained.
// Units mm. Lens faces -Y. USB up. Secure back with thin foam mounting tape.
board=25;
gap=board+0.9;
nutAF=11.65; // nominal 7/16 inch flats plus print clearance
floorT=1.8;
$fn=64;
module slab(w,d,h,r) {
 hull() for(i=[-1,1],j=[-1,1])
 translate([i*(w/2-r),j*(d/2-r),0]) cylinder(r=r,h=h);
}
difference(){
 union(){
  slab(34,29,8,4);
  // Rear plate, side guides and short corner ledges
  translate([0,10.5,7]) slab(gap+5,4,31,1);
  for(i=[-1,1]){
   translate([i*(gap/2+1.25),6.5,7]) slab(2.5,10,31,0.7);
   translate([i*10,5.75,7]) slab(7,6.5,4,0.6);
  }
 }
 translate([0,0,-1]) cylinder(d=7,h=11);
 translate([0,0,floorT]) cylinder(d=nutAF/cos(30),h=8,$fn=6);
}
