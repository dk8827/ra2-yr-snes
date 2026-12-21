// Shared breadth-first search. Expand at most 12 cells in one simulation
// update. The impassable outer ring keeps all eight neighbor reads in range.
#define ROUTE 64
static const int stride[]={-31,1,33,32,31,-1,-33,-32};
static Byte pathLen[LAST+1],pathStep[LAST+1],path[LAST+1][ROUTE];
static Byte searchUsed,searcher,searchX,searchY,epoch,seen[1024],fromDir[1024];
static Word frontier[1024],firstCell,lastCell,backtrack;
static Byte pathTop[LAST+1];
static Byte routeX[LAST+1],routeY[LAST+1],reserved[1024];
static void resetPath(Byte i){
    if(searcher==i)searcher=0;
    pathStep[i]=pathLen[i]=obstruction[i]=0;
}
static Byte clearStep(Word cell,Byte k){
    if(field[cell+stride[k]])return 0;
    if(k&1)return 1;
    // Never squeeze through the corner between two occupied neighbors.
    return !field[cell+vx[k]] || !field[cell+32*vy[k]];
}
// Footprints with an even width extend one cell farther to the east.
// Use the same perimeter for planning and for the actual service action.
static Byte touches(Byte j,Byte x,Byte y){
    Byte w,h;
    w=width[TYPE(j)];h=height[TYPE(j)];
    return x+((w+1)>>1)>=ux[j] && x<=ux[j]+(w>>1)+1 &&
           y+((h+1)>>1)>=uy[j] && y<=uy[j]+(h>>1)+1;
}
static Byte pathLong,choices[9],visit;
static Word centerCell;
static void traceRoute(Byte i){
    Byte k,budget;
    // Retain the first 64 steps, even when the route is longer. Limit
    // backtracking per tick just as we limit the forward search.
    budget=ROUTE;
    while(backtrack!=frontier[0] && budget--){
        k=fromDir[backtrack];
        pathTop[i]=(pathTop[i]+1)&(ROUTE-1);
        path[i][pathTop[i]]=k;
        backtrack-=stride[k];
    }
    if(backtrack!=frontier[0]){pathLong=1;return;}
    pathLen[i]=pathTop[i]+1;
    if(pathLong)pathLen[i]=ROUTE;
    searcher=pathStep[i]=obstruction[i]=0;
}
static void detour(Byte i,Byte tx,Byte ty){
    Word cell,next,start;
    Byte k,budget,x,y,occupied;
    Word goal;
    if(searchUsed || (searcher && searcher!=i))return;
    searchUsed=1;
    start=CELL(ux[i],uy[i]);
    if(!searcher || frontier[0]!=start || tx!=searchX || ty!=searchY){
        searcher=i;searchX=tx;searchY=ty;
        frontier[0]=start;firstCell=0;lastCell=1;backtrack=0;
        if(!++epoch){
            for(cell=0;cell<1024;++cell)seen[cell]=0;
            ++epoch;
        }
        seen[start]=epoch;
    }
    if(backtrack){traceRoute(i);return;}
    goal=CELL(tx,ty);occupied=field[goal];
    budget=12;
    while(firstCell<lastCell && budget--){
        cell=frontier[firstCell++];
#ifdef __CC65__
        centerCell=cell;
        __asm__("jsr neighbors");
        for(visit=0;(k=choices[visit])<8;++visit){
            next=cell+stride[k];
#else
        for(k=0;k<8;++k){
            next=cell+stride[k];
            if(seen[next]==epoch || field[next] || (!(k&1) && !clearStep(cell,k)))continue;
#endif
            x=next&31;y=next>>5;
            if(!inside(x,y))continue;
            seen[next]=epoch;fromDir[next]=k;
            if(next==goal || (occupied && (occupied==WALL ?
               diff(x,tx)<=1 && diff(y,ty)<=1 : touches(occupied,x,y)))){
                backtrack=next;pathTop[i]=ROUTE-1;pathLong=0;
                traceRoute(i);return;
            }
            frontier[lastCell++]=next;
        }
    }
    if(firstCell==lastCell){
        searcher=pathStep[i]=obstruction[i]=0;
        delay[i]=PATH_DELAY;
        if(mission[i]==MOVE){aid[i]=0;mission[i]=GUARD;}
    }
}

static void reserveCells(Byte value){
    Byte i,j,a,b;
    // Keep earlier group orders and the production apron free.
    for(i=6;i<=FLEET;++i)if(kind[i] && mission[i]==MOVE && destX[i])
        reserved[CELL(destX[i],destY[i])]=value;
    for(i=TENT;i<=SIDE;++i)if(kind[i]>=TENT && kind[i]<=FACTORY){
        j=uy[i]+(height[kind[i]]>>1)+1;
        a=ux[i]-((width[kind[i]]-1)>>1);
        for(b=0;b<width[kind[i]];++b)reserved[CELL(a+b,j)]=value;
    }
}

// Assign free cells in rings. Keep the center for the closest selected
// actor, then minimize walking distance to each remaining perimeter slot.
static void formation(Byte x,Byte y){
    Byte i,n,r,a,b,j,best,d,id;
    n=0;
    for(i=6;i<=FLEET;++i)if(selected[i] && mission[i]==MOVE){
        destX[i]=0;++n;
    }
    reserveCells(1);
    for(r=0;n && r<=5;++r)for(a=0;a<=2*r && n;++a)for(b=0;b<=2*r && n;++b){
        if(a && b && a<2*r && b<2*r)continue;
        i=x+a-r;j=y+b-r;
        if(!inside(i,j) || field[CELL(i,j)] || reserved[CELL(i,j)])continue;
        best=255;id=0;
        for(d=6;d<=FLEET;++d)if(selected[d] && mission[d]==MOVE && !destX[d]){
            Byte cost;
            cost=diff(i,ux[d])+diff(j,uy[d]);
            if(cost<best){best=cost;id=d;}
        }
        if(id){destX[id]=i;destY[id]=j;--n;}
    }
    reserveCells(0);
    for(i=6;i<=FLEET && n;++i)if(selected[i] && mission[i]==MOVE && !destX[i]){
        destX[i]=ux[i];destY[i]=uy[i];
    }
}
