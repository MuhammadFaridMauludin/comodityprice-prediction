<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Casts\Attribute;

class Wilayah extends Model
{
    //Hubungkan model ke tabel di db
    protected $table = 'wilayah';
    protected $primaryKey = 'id_wilayah';
    //karena tidak memiliki created_at & updated_at
    public $timestamps = false;
    
    protected function namaLengkap(): Attribute
    {
        return Attribute::get(
            fn () => trim($this->jenis_wilayah . ' ' . $this->nama_wilayah)
        );
    }
}
